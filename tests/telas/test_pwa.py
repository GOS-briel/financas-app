# PWA / Service Worker (ADRs 026-v2 e 033) — migrado do roteiro da 12.8a (34 verificações:
# 19 aqui; as do aviso, do ponto e da tela ficaram em test_configuracoes.py).
import re
from pathlib import Path
from urllib.parse import urlparse

import pytest

from apoio import AGORA, VERSAO_ATUAL, confere, oculto, so_chromium, store, texto, visivel

pytestmark = pytest.mark.telas

RAIZ = Path(__file__).resolve().parents[2]
VERSAO_NOVA = "2099.01.01-1"


def _abrir_controlado(page, frontend):
    """Abre o app e espera o SW assumir a página (clients.claim na 1ª instalação)."""
    page.context.clock.set_fixed_time(AGORA)
    page.goto(frontend.url)
    page.wait_for_function("() => window.Alpine && Alpine.store('app').categorias.length === 8")
    page.wait_for_function("async () => (await navigator.serviceWorker.ready).active.state === 'activated'")
    page.wait_for_function("() => navigator.serviceWorker.controller !== null")


def _dashboard_pronto(page):
    page.wait_for_function("() => { const d = Alpine.$data(document.querySelector('[x-data=\"dashboard\"]'));"
                           " return d.dados !== null && !d.carregando; }")


def _icones_usados():
    fontes = (RAIZ / "frontend/index.html").read_text(encoding="utf-8") \
        + (RAIZ / "frontend/js/util/seletor-categoria.js").read_text(encoding="utf-8")
    return sorted(set(re.findall(r"\bti-[a-z0-9-]+", fontes)))


def test_service_worker_ativo_e_bibliotecas_locais(page, frontend, demo):
    pedidos = []
    page.on("request", lambda r: pedidos.append(r.url))
    _abrir_controlado(page, frontend)
    # `ready` resolve com o worker ativo, que no WebKit ainda pode estar em "activating":
    # espera até 5 s pelo estado final (sem isso a conferência corria com o relógio)
    estado = page.evaluate("""navigator.serviceWorker.ready.then(async (r) => {
        for (let i = 0; i < 50 && r.active && r.active.state !== 'activated'; i++) await new Promise((f) => setTimeout(f, 100));
        return r.active && r.active.state;
    })""")
    confere(estado == "activated", "Service Worker registrado e ativo", estado)
    confere(page.evaluate("navigator.serviceWorker.controller !== null"), "página controlada já na 1ª carga (clients.claim)")
    origens = {urlparse(u).netloc for u in pedidos if u.startswith("http")}
    permitidas = {urlparse(frontend.url).netloc, urlparse(frontend.url_api).netloc}
    confere(origens <= permitidas, "nenhuma requisição à CDN (só o frontend e a API)", origens)
    confere(any("vendor/alpinejs-3.17.5/cdn.min.js" in u for u in pedidos)
            and any("vendor/tabler-icons-3.51.0/fonts/tabler-icons.woff2" in u for u in pedidos),
            "Alpine e Tabler vêm do vendor/")
    usados = _icones_usados()
    resultado = page.evaluate("""async (classes) => {
        await document.fonts.ready;
        const faces = [...document.fonts].filter(f => f.family.includes('tabler-icons'));
        const sem = classes.filter(c => {
            const el = document.createElement('i'); el.className = 'ti ' + c; document.body.appendChild(el);
            const conteudo = getComputedStyle(el, '::before').content; el.remove();
            return !conteudo || conteudo === 'none' || conteudo === '""';
        });
        return { status: faces[0] && faces[0].status, faces: faces.length, sem };
    }""", usados)
    confere(len(usados) == 24 and resultado["sem"] == [] and resultado["status"] == "loaded" and resultado["faces"] == 1,
            f"{len(usados)} ícones usados com glifo e a fonte local carregada", resultado)


def test_manifest_valido_e_instalavel(browser_type, browser_type_launch_args, browser_context_args,
                                      frontend, demo, browser_name, tmp_path):
    so_chromium(browser_name, "erros do manifest e instalabilidade vêm do CDP (Page.getAppManifest)")
    # Perfil PERSISTENTE: o contexto padrão do Playwright é anônimo, e uma janela anônima
    # nunca é instalável (o Chrome responderia "in-incognito", que não é do app)
    contexto = browser_type.launch_persistent_context(str(tmp_path / "perfil"), **browser_type_launch_args,
                                                      **browser_context_args)
    try:
        page = contexto.pages[0] if contexto.pages else contexto.new_page()
        _abrir_controlado(page, frontend)
        cdp = contexto.new_cdp_session(page)
        manifesto = cdp.send("Page.getAppManifest")
        confere(manifesto.get("errors") == [], "manifest sem erros", manifesto.get("errors"))
        instalavel = cdp.send("Page.getInstallabilityErrors")
        confere(instalavel.get("installabilityErrors") == [], "instalável (sem erros de instalabilidade)",
                instalavel.get("installabilityErrors"))
    finally:
        contexto.close()


def test_casca_vem_do_sw_e_a_api_nunca(page, frontend, demo, browser_name):
    so_chromium(browser_name, "Response.from_service_worker só é confiável no Chromium")
    _abrir_controlado(page, frontend)
    respostas = []
    page.on("response", lambda r: respostas.append((r.url, r.from_service_worker)))
    page.reload()
    page.wait_for_function("() => window.Alpine && Alpine.store('app').categorias.length === 8")
    _dashboard_pronto(page)
    casca = [(u, sw) for u, sw in respostas if u.startswith(frontend.url)]
    api = [(u, sw) for u, sw in respostas if u.startswith(frontend.url_api)]
    confere(casca and all(sw for _, sw in casca), "casca servida pelo Service Worker", [u for u, sw in casca if not sw][:3])
    confere(api and not any(sw for _, sw in api), "nenhuma chamada à API servida pelo Service Worker", len(api))
    confere(store(page, "s.pwa.versao") == VERSAO_ATUAL, "versão vem do sw.js", store(page, "s.pwa.versao"))


def test_offline_abre_a_casca_e_tentar_de_novo(page, frontend, demo):
    _abrir_controlado(page, frontend)
    page.context.set_offline(True)
    page.reload()
    page.wait_for_function("() => window.Alpine && Alpine.store('app').erroApi !== null")
    confere(visivel(page.locator("[x-data='dashboard'] h1")), "offline: casca abre (Dashboard)")
    confere("Não foi possível conectar" in (store(page, "s.erroApi") or ""), "offline: faixa de erro")
    confere(visivel(page.locator("[x-data='dashboard'] .dash-erro button")), "offline: botão Tentar de novo")
    page.context.set_offline(False)
    page.locator("[x-data='dashboard'] .dash-erro button").click()
    _dashboard_pronto(page)
    confere(store(page, "s.erroApi") is None, "online de novo: Tentar de novo carrega")


def test_atualizar_carrega_a_versao_nova(page, frontend, demo, trocar_versao_sw):
    _abrir_controlado(page, frontend)
    _dashboard_pronto(page)
    trocar_versao_sw(VERSAO_NOVA)
    page.evaluate("navigator.serviceWorker.getRegistration().then(r => r.update())")
    page.wait_for_function(f"() => Alpine.store('app').pwa.versaoNova === '{VERSAO_NOVA}'")
    visivel(page.locator(".aviso--versao"))
    page.evaluate("window.__antesDeAtualizar = true")
    with page.expect_navigation():
        page.locator(".aviso--versao button", has_text="Atualizar").click()
    page.wait_for_function(f"() => window.Alpine && Alpine.store('app').pwa.versao === '{VERSAO_NOVA}'")
    confere(page.evaluate("window.__antesDeAtualizar === undefined"), "Atualizar recarregou na versão nova")
    confere(store(page, "s.pwa.versaoNova") is None and oculto(page.locator(".aviso--versao"))
            and oculto(page.locator(".ponto-novidade")), "depois de atualizar: sem aviso e sem ponto")
    caches = page.evaluate("caches.keys()")
    confere(caches == [f"financas-casca-{VERSAO_NOVA}"], "só o cache da versão nova", caches)
    page.locator(".barra-inferior [title='Configurações']").click()
    confere(visivel(page.locator("[x-data='configuracoes'] p", has_text="Em dia")), "Configurações: Em dia")


def test_reabrir_com_tudo_fechado_entra_a_versao_nova(page, context, frontend, demo, trocar_versao_sw):
    _abrir_controlado(page, frontend)
    trocar_versao_sw(VERSAO_NOVA)
    page.evaluate("navigator.serviceWorker.getRegistration().then(r => r.update())")
    page.wait_for_function(f"() => Alpine.store('app').pwa.versaoNova === '{VERSAO_NOVA}'")
    page.close()
    # Sem nenhuma página aberta, a versão em espera assume sozinha — mas isso acontece
    # num instante que nenhuma página consegue observar. Cada tentativa abre o app,
    # lê a versão e FECHA de novo (uma página aberta seria um cliente e seguraria a troca).
    pwa = None
    for _ in range(20):
        nova = context.new_page()
        nova.goto(frontend.url)
        nova.wait_for_function("() => window.Alpine && Alpine.store('app').pwa.versao !== null")
        pwa = store(nova, "s.pwa")
        if pwa["versao"] == VERSAO_NOVA:
            break
        nova.close()
        context.pages[0].wait_for_timeout(250) if context.pages else __import__("time").sleep(0.25)
    confere(pwa["versao"] == VERSAO_NOVA and pwa["versaoNova"] is None,
            "reabrir com tudo fechado entra a versão nova", pwa)

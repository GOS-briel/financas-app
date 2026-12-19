# Fatura FICTÍCIA para os testes da tela Importar (ADR-036).
#
# Não existe PDF de fatura no repositório (nem pode existir). Os POSTs de prévia e de
# importação são interceptados no navegador e passam estes dados pelo ENDPOINT REAL
# (main.app, só com o leitor de PDF substituído), gravando no banco do demo.
#
# Nomes OBVIAMENTE inventados. As duas exceções já são do próprio demo (também
# inventadas): "APP DE TRANSPORTE" (o de setembro ganha a sugestão aprendida aqui) e
# "LOJA ONLINE MARKETPLACE" (tem aprendizado semeado -> Roupas).

# Fatura que vence em 10/11/2026: competência novembro (ADR-009), "compras de outubro"
VENCIMENTO = "2026-11-10"

# Mesmo formato do leitor (app/fatura/leitor.py): o sufixo " - Parcela X/Y" já vem na descrição
LANCAMENTOS = [
    {"data": "03/10", "descricao": "PADARIA EXEMPLO", "valor": 18.40, "parcela_atual": None, "parcela_total": None},
    {"data": "05/10", "descricao": "CAFE INVENTADO", "valor": 9.90, "parcela_atual": None, "parcela_total": None},
    {"data": "06/10", "descricao": "CAFE INVENTADO", "valor": 9.90, "parcela_atual": None, "parcela_total": None},
    {"data": "08/10", "descricao": "MERCADO IMAGINARIO", "valor": 234.56, "parcela_atual": None, "parcela_total": None},
    {"data": "10/10", "descricao": "POSTO FAZ DE CONTA", "valor": 150.00, "parcela_atual": None, "parcela_total": None},
    {"data": "12/10", "descricao": "FARMACIA MODELO", "valor": 42.10, "parcela_atual": None, "parcela_total": None},
    {"data": "14/10", "descricao": "LOJA FICTICIA LTDA - Parcela 2/5", "valor": 120.00, "parcela_atual": 2, "parcela_total": 5},
    {"data": "15/10", "descricao": "LIVRARIA DE MENTIRA - Parcela 5/5", "valor": 33.33, "parcela_atual": 5, "parcela_total": 5},
    {"data": "18/10", "descricao": "ACADEMIA FICTICIA - Parcela 3/4", "valor": 89.90, "parcela_atual": 3, "parcela_total": 4},
    {"data": "20/10", "descricao": "APP DE TRANSPORTE", "valor": 27.50, "parcela_atual": None, "parcela_total": None},
    {"data": "22/10", "descricao": "LOJA ONLINE MARKETPLACE", "valor": 61.20, "parcela_atual": None, "parcela_total": None},
    {"data": "25/10", "descricao": "STREAMING DE EXEMPLO", "valor": 39.90, "parcela_atual": None, "parcela_total": None},
]

TOTAL = round(sum(item["valor"] for item in LANCAMENTOS), 2)  # o "total do cabeçalho" confere

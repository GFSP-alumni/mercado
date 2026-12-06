
# Gestão Comercial — MVP acadêmico

MVP com React, Python/FastAPI (dois serviços) e PostgreSQL. **Não usar em produção sem autenticação, autorização, HTTPS, políticas de recuperação e auditoria.** O protótipo funcional é voltado a ambiente local/testes, com dados fictícios.

## Executar

1. `cp .env.example .env` e substitua a senha em **todas** as URLs de banco, mantendo a mesma senha definida em `POSTGRES_PASSWORD`.
2. `docker compose up --build -d`
3. Acesse http://localhost:5173. Docs: http://localhost:8002/docs (estoque), http://localhost:8001/docs (vendas).
4. Interrompa com `docker compose down` (sem `-v` para preservar os dados).

## Fluxo

1. Cadastrar produto com nome, preço e quantidade.
2. Consultar produtos no painel.
3. Criar venda: selecionar produtos e quantidades; venda registra preço atual e aciona reserva/baixa de estoque.
4. Consultar resultado e estoque atualizado.

## Limites conscientes

O software é um **MVP demonstrativo**, não uma solução pronta para comércio real. RNF01 (autenticação) e funcionalidades administrativas não foram implementados nesta versão; não exponha portas dos serviços ao público. A integração entre serviços depende de HTTP síncrono; quedas intermediárias podem deixar registros pendentes e exigir reconciliação. Não inclui emissão fiscal, pagamentos, operação offline nem alerta automático de estoque mínimo. As imagens anteriores são mockups, não screenshots desta execução.

## Verificação

`python -m pip install -r services/requirements.txt`

`python -m pytest -q tests`

Os testes utilizam banco SQLite temporário para verificar regras do serviço de estoque; a implantação principal usa PostgreSQL. Docker não está disponível no ambiente de criação deste arquivo, portanto a execução completa com Compose deve ser validada no computador de destino.

## Evidências e histórico Git

Consulte `git log --date=short --pretty=format:'%h | %s | %ad'` para coletar SHAs **reais**. O repositório acompanha o arquivo ZIP, inclusive a pasta `.git`.

### Dados de exemplo

Cadastre pelo painel os produtos Arroz 5 kg (R$ 25,00, 20 unidades), Feijão 1 kg (R$ 8,00, 15 unidades) e Óleo 900 ml (R$ 7,50, 10 unidades). Registre uma venda com 2 unidades de arroz e 1 unidade de óleo. Total esperado: R$ 57,50; estoques finais: 18 e 9.

### Atenção

O código não contém dados do parceiro real. Para entrega acadêmica, execute o MVP no seu computador, capture telas verdadeiras e use o histórico Git local ou de seu GitHub. Não apresente mockups como captura de execução.

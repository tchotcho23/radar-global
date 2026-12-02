# Radar Global — manual de montagem

1. Crie o repositório `radar-global` no GitHub (público).
2. Envie os 6 arquivos, mantendo as pastas `.github/workflows/`.
3. Settings → Secrets and variables → Actions → New secret
   Nome: DEEPSEEK_API_KEY   Valor: sua chave da DeepSeek
4. Edite `.github/workflows/daily.yml` e troque SEU-USUARIO na linha SITE_URL.
5. Settings → Pages → Source: Deploy from a branch → main → /docs → Save.
6. Actions → "Radar Global diário" → Run workflow (para testar agora).
7. Em ~2 minutos, acesse https://SEU-USUARIO.github.io/radar-global/

Todos os dias às 07h (Brasília) o site se atualiza sozinho.
Para trocar fontes, edite apenas feeds.json.

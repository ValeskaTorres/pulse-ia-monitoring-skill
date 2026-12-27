---
name: pulse-ia
description: Gera um painel HTML de leitura rápida com as novidades de IA (arXiv cs.AI e VentureBeat AI), traduzido para português. Use quando o usuário pedir "resumo rápido de IA", "atualizações recentes", "o que mudou em IA", "pulse ia", ou uma data específica (ex.: "o que mudou em IA em 15-03-2025").
---

# Pulse IA

Gera `pulse-ia-DD-MM-AAAA.html`, um dashboard de leitura rápida, salvo na **pasta conectada** (diretório de trabalho atual).

## Fontes (somente estas)
- https://arxiv.org/list/cs.AI/recent
- https://venturebeat.com/category/ai/

Exceção: se o usuário informar uma **data específica** e as fontes acima não trouxerem nada (o script já tenta API do arXiv e wp-json do VentureBeat, ampliando a janela para ±2 dias), use WebSearch/WebFetch para buscar notícias de IA daquela data (podem ser outras fontes, inclusive de 2025) e registre isso em `sources` no JSON curado.

## Foco da curadoria
Novas tecnologias de IA · movimentações de empresas · tendências relevantes · atualizações importantes para quem cria produtos.

## Passo a passo

1. **Coletar** (os logs aparecem no terminal; se uma fonte falhar, o script continua com a outra):
   ```bash
   python .claude/skills/pulse-ia/scripts/pulse.py fetch --out pulse-ia-dados.json
   # com data específica:
   python .claude/skills/pulse-ia/scripts/pulse.py fetch --date DD-MM-AAAA --out pulse-ia-dados.json
   ```
   Use `python` (ou `py` no Windows). Só biblioteca padrão.

2. **Curar e traduzir** — leia `pulse-ia-dados.json` e crie `pulse-ia-curado.json` com:
   ```json
   {
     "mode": "recente|historico", "date": "DD-MM-AAAA", "generated_at": "DD/MM/AAAA HH:MM",
     "summary_pt": "2–4 frases: o que importa hoje", "summary": "mesmo resumo em inglês",
     "featured": [ {"title":"...", "title_pt":"...", "summary":"...", "summary_pt":"1–2 frases", "url":"...", "source":"...", "date":"AAAA-MM-DD", "tag":"Tecnologia|Empresas|Tendência|Produto|Pesquisa"} ],
     "secondary": [ {"title":"...", "title_pt":"...", "url":"...", "source":"...", "date":"...", "tag":"..."} ],
     "sources": <copie "sources" do JSON coletado>
   }
   ```
   - `featured`: 5–7 itens mais relevantes (mistura de VentureBeat e arXiv; priorize impacto prático para produtos). O 1º vira o card maior.
   - `secondary`: 10–20 itens restantes, só título.
   - Traduza títulos e resumos para português do Brasil (mantenha nomes de modelos/empresas). Mantenha os campos originais em inglês para o botão "Ver original".
   - Não invente fatos além do que está nos títulos/resumos coletados; mantenha a `url` original.
   - Mantenha `date`/`mode` iguais aos do JSON coletado.

3. **Renderizar, salvar e abrir no navegador**:
   ```bash
   python .claude/skills/pulse-ia/scripts/pulse.py render --data pulse-ia-curado.json
   ```
   Salva em `pulse-ia-DD-MM-AAAA.html` no diretório atual (use `--outdir` só se o usuário pedir outra pasta; `--no-open` para não abrir o navegador).

4. **Responder** com 3–5 linhas: caminho do arquivo, fontes que funcionaram/falharam, e os 2–3 destaques.

## Design (já implementado no script)
Fundo `#fffdf7`, texto `#2b2d42`, roxo `#6d597a`, amarelo `#f2cc8f`. Fraunces (títulos), Instrument Sans (texto), Space Grotesk (metadados). Topo com título+data e resumo do dia; Bloco 1 com cards grandes; Bloco 2 com lista compacta; rodapé com data de geração e fontes. Clique no card abre o link original; há link "Abrir página traduzida" e botão PT/EN; layout responsivo.

## Regras
- Continuar mesmo se uma fonte falhar; mostrar logs no terminal.
- Abrir automaticamente no navegador.
- Arquivos intermediários (`pulse-ia-dados.json`, `pulse-ia-curado.json`) podem ser mantidos na pasta ou removidos ao final.

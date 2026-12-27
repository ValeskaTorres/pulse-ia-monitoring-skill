# Pulse IA: Skill de Monitoramento de Notícias de IA

**Português** · [English](README.en.md)

Skill do Claude Code que coleta as novidades de IA (arXiv cs.AI e VentureBeat AI), cura e traduz para português e gera um painel HTML de leitura rápida.

## Problema

Acompanhar o que muda em IA exige abrir várias fontes todos os dias. A skill automatiza a coleta e deixa o julgamento (o que é relevante para quem cria produtos) com o Claude.

## Dados

Fontes públicas, usadas somente para leitura:
- arXiv cs.AI (lista recente)
- VentureBeat, categoria AI

Em [`examples/`](examples) há um painel gerado em 17/11/2026 e o JSON curado correspondente.

## Ferramentas

Claude Code (skill) · Python (somente biblioteca padrão) · HTML e CSS gerados pelo script

## Método

1. **Coletar** (`pulse.py fetch`): lê as duas fontes e continua mesmo se uma falhar; aceita uma data específica.
2. **Curar e traduzir:** o Claude escolhe 5 a 7 destaques e 10 a 20 itens secundários, traduz para português e não inventa fatos além do que foi coletado.
3. **Renderizar** (`pulse.py render`): gera `pulse-ia-DD-MM-AAAA.html` com cards, resumo do dia e botão PT/EN.

Instruções completas em [`.claude/skills/pulse-ia/SKILL.md`](.claude/skills/pulse-ia/SKILL.md).

## Como rodar

```bash
python .claude/skills/pulse-ia/scripts/pulse.py fetch --out pulse-ia-dados.json
# peça ao Claude para curar e criar pulse-ia-curado.json, depois:
python .claude/skills/pulse-ia/scripts/pulse.py render --data pulse-ia-curado.json
```

No Claude Code, basta pedir "pulse ia".

## O que aprendi

Dividir a skill em uma parte determinística (script) e outra que exige julgamento (curadoria) deixou o fluxo mais confiável. O script não depende de IA e a IA não precisa raspar páginas.

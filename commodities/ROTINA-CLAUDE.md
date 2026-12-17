# Rotina diária do boletim de commodities (Claude)

Substitui o Grok + Cursor desde 17/12/2026. Roda de segunda a sexta, por volta das 7h30 (Brasília), numa sessão nova.
Escreve só em `commodities/data.json` e numa linha do `CLAUDE.md`. Nunca mexe no visual (`index.html`, `sw.js`) nem em outros apps do repositório.

## Regras que não se quebram
1. **Nunca invente dados.** Preço, número, data ou fonte que você não leu numa fonte real não entra. Na dúvida, deixe como está e diga que não atualizou.
2. Todo tópico de notícia termina com a fonte entre parênteses, ex.: "(Reuters)", "(USDA, via Barchart)".
3. Preços e variações em decimal com vírgula (nunca frações).
4. Ativos: os 14 que já estão no `data.json`. Sem café e sem boi/carne.
5. O resultado é para o pai do Diego: português simples, sem jargão, tópicos curtos (uma linha cada).

## Passo a passo

### 1. Preços (automático)
```bash
git pull --rebase
R=repos/dKonrad88/hubpessoal   # use a API REST: o GraphQL do gh é bloqueado nas sessões do Claude
gh api -X POST $R/actions/workflows/commodities-daily.yml/dispatches -f ref=main
sleep 20
for i in $(seq 1 30); do st=$(gh api "$R/actions/workflows/commodities-daily.yml/runs?per_page=1" -q '.workflow_runs[0] | "\(.status) \(.conclusion)"'); echo "$st"; case "$st" in completed*) break;; esac; sleep 10; done
git pull --rebase
```
O workflow roda `commodities/build_prices.py`: atualiza `price`, `priceKg`, `chg`, `chgDir`, `orig`, `priceDate`, `chgFrom`, `tech` e o último ponto das séries dos 8 ativos do Yahoo (CL, NG, ZC, ZS, ZW, KE, SB, CC). **Não recalcule esses campos à mão.** Se o workflow falhar, siga com os preços que estão no arquivo e escreva no `asOf` que os preços não foram atualizados.

### 2. Os 6 ativos sem cotação automática
Etanol hidratado B3 (ETH1!), Amendoim (PK1!, Zhengzhou), Óleo de palma (FCPO1!), Óleo de palmiste (FPKO1!), Leite NZ (MKP1!), Manteiga (CB1!).
- Procure na web o **fechamento** mais recente com data explícita numa fonte (ex.: Reuters/Business Recorder/Bernama para palma; NZX ou GDT para leite; Cepea ou B3 para etanol; Barchart/USDA para manteiga).
- Só atualize se achar **número e data** na fonte. Então recalcule, com as fórmulas abaixo, `price`, `priceKg`, `chg`/`chgDir` (contra o fechamento anterior, mesmo vencimento), `orig` (cotação original + câmbio + fonte), `priceDate` (AAAA-MM-DD do preço), `chgFrom` (AAAA-MM-DD da base) e o último ponto de `monthly`/`monthlyKgBRL` (`monthlyKgBRL[-1]` = valor do `priceKg`).
- Não achou? **Deixe tudo como está.** O app mostra sozinho "Preço de DD/MM, sem cotação automática" quando passa de 2 dias úteis.
- O palmiste não tem negócio desde 08/2024: o preço é só ajuste de referência. Diga isso quando falar dele.

**Fórmulas** (câmbio: use o dólar do `orig` dos ativos do Yahoo de hoje, que é o BRL=X)
| Ativo | US$ | R$/kg | casas no price |
|---|---|---|---|
| Etanol | R$/m³ ÷ USDBRL → "US$ x/m³" | R$/m³ ÷ 789, com "≈ " | 2 |
| Amendoim | ¥/t ÷ USDCNY → "US$ x/t" | US$/t ÷ 1000 × USDBRL | 0 |
| Palma, palmiste | RM/t ÷ USDMYR → "US$ x/t" | US$/t ÷ 1000 × USDBRL | 0 |
| Leite NZ | NZ$/kgMS × NZDUSD → "US$ x/kg sólidos" | US$ × USDBRL, termina em "/kg sólidos" | 2 |
| Manteiga | US¢/lb ÷ 100 → "US$ x/lb" | US$/lb ÷ 0,453592 × USDBRL | 4 |
`priceKg` com 2 casas (3 se < R$ 0,10). Separador: vírgula decimal, ponto de milhar. `chg`: "▲ +1,2%", "▼ −0,4%" (sinal "−"), "► 0,0%".

### 3. Notícias (todos os 14)
- Período: desde a edição anterior (campo `date` do arquivo). Segunda-feira cobre desde sexta.
- Antes de escrever: `prevNews = [bullets de ontem, prevNews[0] de ontem]` e `prevNewsDates = [newsDate de ontem, prevNewsDates[0] de ontem]`.
- `bullets`: 2 a 4 tópicos **novos** (não repita os de `prevNews`). 1º tópico: o movimento do preço com os números do arquivo ("Cai 1,3% desde 15/12, a US$ 4,39/bu"). Demais: fatores do período com números e fonte. Nada novo? Um tópico "Sem notícias novas desde DD/MM".
- `newsDate`: "Qui, 17/12".

### 4. Tendências (1, 2, 3 e 6 meses — "A", "N", "Q")
Comece pela regra técnica (campo `tech`, só nos 8 ativos do Yahoo), depois ajuste com fundamentos:
- **1 e 2 meses:** preço acima da média de 50 dias e média de 50 subindo (`sma50` > `sma50_20dAgo`) → base Alta; abaixo e caindo → base Queda; misto → Neutro.
- **3 e 6 meses:** `sma50` acima de `sma200` → base Alta; abaixo → base Queda; diferença < 2% → Neutro.
- Fundamentos (WASDE/USDA, EIA, AIE, OPEP, ICCO, MPOB, GDT, El Niño) podem **mudar a base em um passo**, só com fato citado no `why`.
- Nos 6 ativos sem `tech`, só fundamentos.
- **Só mude uma tendência com motivo real** e, no caso da regra técnica, se o preço estiver mais de 1% do outro lado da média (evita vai e vem). Visão analítica, não recomendação.
- `changed`: índices que mudaram **hoje** (0 = 1 mês … 3 = 6 meses). Nos outros ativos, `[]`.
- `why`: **um texto só** (string), frases separadas por ". ", agrupadas por prazo: "1 e 2 meses — queda: … 3 e 6 meses — neutro: …". Com números e a fonte da projeção. Mude só onde houve fato novo.

### 5. El Niño
- `elNinoGauge.now`: último índice semanal relativo do Niño 3.4 do serviço de clima da Austrália (bom.gov.au/climate/enso). `forecast`: pico previsto pelos modelos (NOAA/CPC, BoM, consenso). Só valores lidos numa fonte.
- `elNino`: tópicos em linguagem de leigo, sem siglas soltas: estado atual, 1 por produto afetado (sobe ou desce o preço) e, no fim, quando sai o próximo boletim. Sem novidade: mude só o último tópico.
- `elNinoLead`: uma frase curta.

### 6. Safra
`safraMundo`/`safraBrasil` só mudam com número oficial novo (WASDE, USDA FAS, ICCO, RFA). Normalmente não mexa.

### 7. Raiz do arquivo
- `updatedAt`: `TZ=America/Sao_Paulo date "+%d/%m/%Y às %H:%M"` + " (Brasília)".
- `date` ("17/12/2026"), `weekday` ("Quinta-feira"), `period` ("16/12 a 17/12").
- `asOf`: de quando são notícias e preços, fonte dos preços (Yahoo Finance + o que veio da web) e câmbio.
- `panorama`: uma frase com os destaques e as tendências que mudaram ("Nenhuma tendência mudou." se for o caso).
- `footnote`: "Tendências: visão analítica revisada em DD/MM/AAAA com base em médias de 50 e 200 dias, notícias e projeções publicadas — não é recomendação."
- `sources`: entra `{"group": "Edição de DD/MM", "links": [{title, site, href}]}` com os links usados hoje; ficam só as 2 edições mais recentes e os grupos por commodity.
- Não crie campos novos nem tire os que existem.

### 8. Conferir e publicar
```bash
python3 commodities/check_data.py            # tem de dizer "data.json ok"
```
- Releia cada tópico, `why` e tendência contra os números do arquivo. Remova o que não puder confirmar.
- Escreva **uma linha** no topo do "Log de handoff" do `CLAUDE.md`: "- **AAAA-MM-DD — Commodities: edição das HH:MM (Claude):** tendências que mudaram; ativos sem preço novo; problemas."
- Commit e push direto na `main`:
```bash
git add commodities/data.json CLAUDE.md
git commit -m "commodities: edição de DD/MM/AAAA"
for i in 1 2 3; do git pull --rebase && git push origin HEAD:main && break; sleep 5; done
```
- Confira no ar (1 a 2 min): `curl -s "https://dkonrad88.github.io/hubpessoal/commodities/data.json?t=$(date +%s)" | head -c 200`

### 9. Resposta final da sessão
Três linhas: o que foi publicado, as tendências que mudaram e o que ficou sem atualizar (e por quê).

# Quanto custa vídeo por IA? Um guia vivo, com os clipes para você julgar

**Autor:** Marcelo Samoilenko ([GitHub @msamoilenko](https://github.com/msamoilenko) · [Winserv](https://winserv.com.br/?utm_source=github&utm_medium=readme_pt&utm_campaign=rtx5090_video_study) — infraestrutura de TI · [Infinity Retouch](https://infinityretouch.com/?utm_source=github&utm_medium=readme_pt&utm_campaign=rtx5090_video_study) — software de retoque & IA · QA em estúdio comercial com [Sibele Costa](https://sibelecosta.com.br/?utm_source=github&utm_medium=readme_pt&utm_campaign=rtx5090_video_study))

**Última atualização: 2026-12-26.** Os mesmos quatro prompts para cada modelo, quanto cada clipe custou em dólar e os
próprios clipes. Este guia não aponta o melhor modelo: ele mede o custo, e você julga o resultado.

[English](README.md) · [Custos em detalhe (EN)](docs/costs.md) · [Protocolo de atualização (EN)](docs/update-protocol.md) · [Julgue você mesmo (EN)](docs/judge/index.html) · [Agent Skill (EN)](skills/rtx5090-open-video/SKILL.md) · [Estudo de dezembro de 2026](docs/history-2026-12.pt-BR.md)

## Quanto custa um vídeo de 10 minutos?

600 segundos, cerca de 120 clipes de 5 segundos, classe 720p, só a geração (sem roteiro, voz ou edição).

| Tentativas por clipe | LTX-2.5 em RTX 5090 alugada | API Gemini Omni 1.2 Flash | API Muse Video 2 | API Kling 3 Standard, com áudio |
|---|---:|---:|---:|---:|
| Todo clipe serve de primeira | **US\$ 0,75 a 1,40** | US\$ 42 | US\$ 48 | US\$ 76 |
| 2 tentativas | US\$ 1,43 a 2,25 | US\$ 84 | US\$ 96 | US\$ 151 |
| 3 tentativas | US\$ 2,12 a 3,10 | US\$ 126 | US\$ 144 | US\$ 227 |

- **O número de tentativas é suposição**, não medição. Ele muda de um modelo para outro e é o que decide o preço real:
  veja os clipes e use o seu número.
- A faixa do LTX-2.5 vem de duas sessões reais e já inclui ligar a máquina e baixar os pesos. As colunas de API são
  preços de tabela lidos em 2026-12-26; só o Muse foi cobrado aqui (US\$ 1,60 por 20 segundos, igual à tabela).
- Alugar também toma o tempo de alguém para preparar e acompanhar a máquina. Esse tempo não está no preço.

Fontes, sessões e contas: [docs/costs.md](docs/costs.md).

## O que o LTX-2.5 entrega por esse dinheiro

Cerca de US\$ 0,004 a 0,005 de GPU por clipe, com áudio. Primeira seed de cada cena, sem escolher. Clique para ver o clipe.

| Retrato | Mãos | Caminhada | Noite |
|---|---|---|---|
| [![Retrato ao pôr do sol](docs/assets/ltx25/s1_portrait.jpg)](benchmarks/study-v3-2026-12-21/clips/v3_ltx25_s1_portrait_s42_00001_.mp4) | [![Mãos levantando uma caneca](docs/assets/ltx25/s2_hands.jpg)](benchmarks/study-v3-2026-12-21/clips/v3_ltx25_s2_hands_s42_00001_.mp4) | [![Mulher caminhando na praia](docs/assets/ltx25/s3_walk.jpg)](benchmarks/study-v3-2026-12-21/clips/v3_ltx25_s3_walk_s42_00001_.mp4) | [![Homem com guarda-chuva à noite](docs/assets/ltx25/s4_night.jpg)](benchmarks/study-v3-2026-12-21/clips/v3_ltx25_s4_night_s42_00001_.mp4) |

Os 12 clipes do LTX-2.5 estão [nesta pasta](benchmarks/study-v3-2026-12-21/clips), com os [prompts](benchmarks/study-v3-2026-12-21/prompts.json).

**Julgue você mesmo:** [docs/judge/index.html](docs/judge/index.html) mostra dois clipes sem nome, do mesmo prompt, e
revela modelo e custo depois da escolha. Não coleta nada. O GitHub não executa HTML: clone o repositório e abra o
arquivo no navegador. Modelos na página: LTX-2.5, Wan 2.2 14B + Lightning e Wan 2.2 5B.

## Tempo e memória numa RTX 5090 (modelos abertos)

| Modelo | Tempo por clipe | Pico de VRAM | Custo de GPU por clipe | Outra pessoa em cena, contra o prompt | Licença |
|---|---:|---:|---:|---:|---|
| LTX-2.5 distilled int8, com áudio | 26 s (16 s em máquina mais rápida) | 31,2 GiB | US\$ 0,0047 (0,0041) | 0 de 12 | [LTX-2.x](https://raw.githubusercontent.com/Lightricks/LTX-2/main/LICENSE-2_x): grátis abaixo de US\$ 10 milhões de receita anual |
| Wan 2.2 14B fp8 + Lightning, 4 passos | 151 s | 29,8 GiB | US\$ 0,0271 | 6 de 12 | Apache-2.0 |
| Wan 2.2 5B fp16 | 111 s | 29,0 GiB | US\$ 0,0199 | 0 de 12 | Apache-2.0 |

Cerca de 5 segundos, 1280×704, 24 fps, prompt novo com o modelo já carregado, ComfyUI v0.49.0 com SageAttention. Uma
IA (Claude) fez a checagem de pessoas em três quadros de cada clipe, então uma figura breve pode ter escapado. Modelos por API
não têm esses números porque o hardware não é visível.

Os dois tempos do LTX-2.5 são de placas de 575 W. A máquina de dezembro transferia dados para a GPU a 26,8 GB/s e a de
2026-12-26 a 53,4 GB/s, e 11 dos 12 clipes saíram com os quadros decodificados idênticos (hash
do ffmpeg no fluxo de vídeo; o som foi idêntico em 9). Evidência: [linhas do LTX-2.5 na segunda sessão](benchmarks/update-2026-12-h3/results_ltx25.csv).

## O que não aparece, e por quê

- **MiniMax H3:** pesos abertos desde agosto de 2026 e um dos mais usados hoje. A [licença](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE)
  não permite usar nem exibir o modelo, os vídeos gerados ou os resultados na União Europeia, no Reino Unido, na
  Coreia do Sul e nos EUA sem autorização separada ([formulário](https://platform.minimax.io/h3-license)), e esta
  página é visível lá. O autor rodou o modelo em particular e não publica os resultados.
- **Muse Video 2:** quatro clipes foram feitos para conferir o preço. Os [termos da Meta](https://dev.meta.ai/legal/terms-of-service)
  limitam os lugares onde os vídeos podem ficar disponíveis, então eles ficam de fora até isso se resolver.
- **Não testados:** Kling 4, Gemini Omni, Runway, SANA-Video 2.5, Vidu-S3, SenseNova-Realita e FastPAN2. Imagem para vídeo não foi testado em nenhum modelo.

## Histórico

O estudo de dezembro de 2026 comparou LTX-2.5, dois Wan 2.2 e o HunyuanVideo 1.5: 76 clipes, US\$ 7,57, com todos os
clipes, logs e recibos. As notas de qualidade são a opinião de uma pessoa, o autor, e ficam guardadas como tal:
**[docs/history-2026-12.pt-BR.md](docs/history-2026-12.pt-BR.md)** · [relatório completo (EN)](docs/study-v3-2026-12-22.md) · [metodologia (EN)](docs/methodology.md).

---

## Mapa do repositório

```text
benchmarks/study-v3-2026-12-21/  ESTUDO CONTROLADO v3: prompts.json, host_preflight.json,
                                 checkpoints_sha256.json, 43 clipes, quatro comparativos 2x2 MP4,
                                 contactsheets/, results.csv, ltx_audio_metrics.csv,
                                 blind_scorecard_raw.csv, blind_scores_unblinded.csv,
                                 results/ (JSONs por nó via WebSocket + CSVs VRAM 500 ms), final/, logs/
benchmarks/update-2026-12-h3/     rodada de 2026-12-26: prompts, template do workflow, resultados do LTX-2.5
benchmarks/attention-ab-2026-12-22/  A/B de velocidade SageAttention vs SDPA no mesmo host (16 clipes, sem nota de qualidade)
benchmarks/beach-v2-2026-12-21/  rodada exploratória v2 (praia prescritivo, 8 clipes, SDPA)
benchmarks/beach-2026-12-21/     rodada exploratória praia v1 (4 clipes, NJ 417W + Itália 582W)
benchmarks/night-2026-12-21/     rodada exploratória noite v1 (5 clipes incl. Wan A14B 20-step)
docs/                            costs.md, update-protocol.md, judge/ (página do par cego), history-2026-12.pt-BR.md,
                                 study-v3-2026-12-22.md (EN), methodology.md (EN),
                                 provenance.md (EN), relatórios v1/v2 (pt-BR) e assets/ (prints ao vivo)
docs/reference/                  guia UI→API da Comfy-Org, object_info v0.49.0 e licença MIT
scripts/                         run_study_v3.py (orquestrador autônomo + watchdog),
                                 make_blind_pack.py (normalizador CBR + avaliador cego HTML), analyze_scores.py,
                                 pick_strict.py (com gpu_max_power >= 575), vast_api.py, remote/
skills/rtx5090-open-video/       SKILL.md instalável para Claude Code, Antigravity, Codex e Cursor
receipts/                        snapshots JSON por instância Vast.ai (UTC e gasto)
logs/                            log bruto do ComfyUI da sessão noturna v1
```

## Reproduzir o Estudo v3

1. Grave sua chave da Vast.ai localmente (fora do repositório):
   `mkdir -p ~/.config/vastai && chmod 700 ~/.config/vastai && printf '%s\n' "$VAST_API_KEY" > ~/.config/vastai/vast_api_key && chmod 600 ~/.config/vastai/vast_api_key`
2. Leia e aceite a licença upstream **LTX-2.x Community License** em `https://huggingface.co/Lightricks/LTX-2.5` (e confira as restrições jurisdicionais do Hunyuan em [NOTICE.md](NOTICE.md)).
3. Gere localmente os 48 JSONs de workflow em `final/` e confira estimativas de tempo sem gastar nada (não valida schema contra um servidor ComfyUI remoto):
   `mkdir benchmarks/my-rerun && cp benchmarks/study-v3-2026-12-21/prompts.json benchmarks/my-rerun/`
   `python3 scripts/run_study_v3.py --study-dir benchmarks/my-rerun --dry-run`
   *(Pasta que já tem `results.csv` é recusada: uma nova corrida não sobrescreve a evidência publicada.)*
4. Dispare a corrida autônoma com teto de orçamento, verificação SHA-256 dos pesos e três camadas de destruição da instância:
   `LTX_CONFIRM_LICENSE=1 python3 scripts/run_study_v3.py --study-dir benchmarks/my-rerun --max-usd 3.20`
   **Isto gasta dinheiro real.** A versão atual completou um aluguel inteiro em 2026-12-26 e destruiu a máquina no fim.
   Os desligamentos de emergência, para uma corrida que trava, não foram acionados em aluguel real. Acompanhe o console
   da Vast.ai e confirme no fim que nenhuma instância ficou ligada.
5. Avalie o pacote cego no navegador (`blind_eval/review.html`; use `make_blind_pack.py prepare benchmarks/study-v3-2026-12-21 --reuse-key` para recriar exatamente os mesmos 43 MP4s cegos para um 2º avaliador) e destrave as métricas:
   `python3 scripts/make_blind_pack.py score benchmarks/my-rerun ~/Downloads/SCORECARD.csv --rater seunome`
6. Recalcule as estatísticas (funciona também nos CSVs publicados do v3):
   `python3 scripts/analyze_scores.py benchmarks/study-v3-2026-12-21 benchmarks/study-v3-2026-12-21/blind_scores_unblinded.csv`

## Usar como Agent Skill (`Claude Code` · `Antigravity` · `Codex` · `Cursor`)

O runbook operacional com o custo antes de alugar, escolha de modelo, filtro `>= 575 W` na Vast.ai,
`--use-sage-attention`, template de prompt sem duplicação de sujeito e duplo watchdog de teardown
está pronto para instalação em [`skills/rtx5090-open-video/SKILL.md`](skills/rtx5090-open-video/SKILL.md):

```bash
# Instalar via CLI de skills
npx skills add msamoilenko/rtx5090-open-video-study

# Ou copiar direto do clone local:
cp -r skills/rtx5090-open-video ~/.claude/skills/
cp -r skills/rtx5090-open-video ~/.gemini/config/skills/
```

## Limitações

- **Quatro cenas, um idioma, só texto para vídeo.** As três seeds de uma cena usam o mesmo prompt, então 12 clipes não
  são 12 amostras independentes.
- **Cada modelo roda no padrão oficial dele**, então resolução, passos e precisão mudam entre modelos.
- **Preço muda.** Ofertas de GPU variam a cada hora e APIs mudam sem aviso. Confira os links antes de orçar.
- **O custo do LTX-2.5 vem de dois aluguéis.** Outra máquina pode ser mais lenta, e uma sessão pode falhar e ser cobrada.

## Licença, atribuição e disclosure

- **Código** (`scripts/`): licença MIT — Copyright (c) 2026 Marcelo Samoilenko ([LICENSE](LICENSE)).
- **Texto, tabelas, medições e layouts de contact sheets**: CC BY 4.0
  ([LICENSE-CC-BY-4.0](LICENSE-CC-BY-4.0)) — credite **"Marcelo Samoilenko (2026)"** com link
  para este repositório.
- **Templates upstream, modelos e clipes gerados**: templates/guias da Comfy-Org são MIT
  ([docs/reference/LICENSE-comfy-org](docs/reference/LICENSE-comfy-org)); pesos e vídeos gerados
  seguem a licença de cada modelo — veja [NOTICE.md](NOTICE.md).
- **Declaração de vínculos**: estudo independente financiado por Marcelo Samoilenko
  (fundador da [Winserv](https://winserv.com.br/?utm_source=github&utm_medium=readme_pt_footer&utm_campaign=rtx5090_video_study),
  da [Infinity Retouch](https://infinityretouch.com/?utm_source=github&utm_medium=readme_pt_footer&utm_campaign=rtx5090_video_study)
  e do estúdio [Sibele Costa](https://sibelecosta.com.br/?utm_source=github&utm_medium=readme_pt_footer&utm_campaign=rtx5090_video_study)),
  sem patrocínio ou revisão da Vast.ai ou dos fabricantes dos modelos. Sem links de
  afiliado — veja [DISCLOSURE.md](DISCLOSURE.md).

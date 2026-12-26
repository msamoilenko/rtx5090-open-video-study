# Estudo de dezembro de 2026, como foi publicado

Mantido sem mudanças a partir do README de 2026-12-26. **As notas de qualidade abaixo são a opinião de uma pessoa, o autor.**
O guia não dá mais nota a clipes: veja o [README](../README.pt-BR.md) e o [protocolo de atualização](update-protocol.md) (em inglês).

<p align="center">
  <a href="study-v3-2026-12-22.md">
    <img src="assets/v3_hero_video_wall.gif" alt="Estudo v3 Texto para Vídeo Open-Weights na RTX 5090 — Video Wall 2x2 nas 4 cenas" width="100%">
  </a>
</p>

| `s1_portrait` — Retrato 85 mm Golden Hour ([MP4 2×2](../benchmarks/study-v3-2026-12-21/v3_comparison_s1_portrait_s42_2x2.mp4)) | `s2_hands` — Mãos & Xícara 50 mm ([MP4 2×2](../benchmarks/study-v3-2026-12-21/v3_comparison_s2_hands_s42_2x2.mp4)) |
|---|---|
| [![s1_portrait 4x6 grid](../benchmarks/study-v3-2026-12-21/contactsheets/v3_grid_s1_portrait_s42.jpg)](../benchmarks/study-v3-2026-12-21/v3_comparison_s1_portrait_s42_2x2.mp4) | [![s2_hands 4x6 grid](../benchmarks/study-v3-2026-12-21/contactsheets/v3_grid_s2_hands_s42.jpg)](../benchmarks/study-v3-2026-12-21/v3_comparison_s2_hands_s42_2x2.mp4) |
| **`s3_walk` — Caminhada na Praia 35 mm ([MP4 2×2](../benchmarks/study-v3-2026-12-21/v3_comparison_s3_walk_s42_2x2.mp4))** | **`s4_night` — Noite de Chuva & Neon 35 mm ([MP4 2×2](../benchmarks/study-v3-2026-12-21/v3_comparison_s4_night_s42_2x2.mp4))** |
| [![s3_walk 4x6 grid](../benchmarks/study-v3-2026-12-21/contactsheets/v3_grid_s3_walk_s42.jpg)](../benchmarks/study-v3-2026-12-21/v3_comparison_s3_walk_s42_2x2.mp4) | [![s4_night 4x6 grid](../benchmarks/study-v3-2026-12-21/contactsheets/v3_grid_s4_night_s42.jpg)](../benchmarks/study-v3-2026-12-21/v3_comparison_s4_night_s42_2x2.mp4) |

---

## Resultado principal — Estudo v3 (1 host 575 W · `--use-sage-attention` · 3 regimes · 43/43 avaliados às cegas em vídeo)

Todos os clipes: **121 frames · 24 fps · 5,04 s · classe 720p** (`1280×704` Wan/LTX; `1280×720`
Hunyuan), executados num **único host RTX 5090 `verified`** (Pensilvânia, EUA; oferta `66660834`,
instância `67315744`; TDP **575 W**, PCIe H2D pinned **26,8 GB/s**, **US\$ 0,64606/h**,
`--use-sage-attention` validado no boot, todos os 17 checkpoints verificados por tamanho exato
antes de iniciar o relógio contra o [manifesto SHA-256 de 17 arquivos](../benchmarks/study-v3-2026-12-21/checkpoints_sha256.json)
capturado 30 min antes e restart limpo do ComfyUI antes do `cold` de cada modelo). Antes de ver
nomes de arquivos ou grades, os **43 clipes** foram padronizados em MP4s mudos `1280×704` CBR
`8 Mbps` (`4,76–4,84 MiB`, sem tags; crop simétrico de `8 px` topo/base no Hunyuan `720p` para não
revelar o modelo pela resolução) e **avaliados às cegas em loop** em 4 cenas de estresse × 3 seeds
(`42, 1234, 2026`).

| Modelo (`--use-sage-attention`) | Clipes (`N`) | `T_cold` (processo limpo) | `T_warm_prompt` (novo prompt) | `T_warm_seed` (mesmo prompt) | Pico VRAM (`warm_prompt` / `warm_seed`) | Custo GPU warm / clipe | Aprovação Comercial Cega (`suj=1 & mov=2`, IC 95%) | Estrito: e sem outras pessoas em cena | **Custo Marginal GPU / Take Comercial** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **LTX-2.5 distilled int8** (+ áudio estéreo) | 12 | 64,7 s | **26,3 s** | 22,8 s | `31,2 / 28,0–29,0 GiB` | US\$ 0,0047 | **11/12 (91,7%)** `[65–99%]` | **11/12** | **US\$ 0,0052** (`28,7 s` GPU) |
| **Wan 2.2 A14B fp8 + Lightning 4-step** | 12 | 161,5 s | **151,2 s** | 151,0 s | `29,3–29,8 / 24,2–25,5 GiB` | US\$ 0,0271 | **5/12 (41,7%)** `[19–68%]` | **3/12** | **US\$ 0,0651** (`6,0 min` GPU) |
| **HunyuanVideo 1.5 720p fp16** | 7 | 771,6 s | **760,0 s** | 759,2 s | `31,3 / 31,3 GiB` | US\$ 0,1364 | **5/7 (71,4%)** `[36–92%]` | **4/7** | **US\$ 0,1909** (`17,7 min` GPU) |
| **Wan 2.2 TI2V-5B fp16** | 12 | 120,2 s | **110,9 s** | 110,7 s | `27,7–29,0 / 24,6–25,7 GiB` | US\$ 0,0199 | **0/12 (0,0%)** `[0–24%]` | **0/12** | **N/D — 0/12 observado** (`US$ 0,0796` c/ `mov>=1 & cam>=1`) |

*Estrito* também reprova clipes com estranhos ao fundo, que todos os prompts proíbem e a avaliação cega
deixou passar ([correção](study-v3-2026-12-22.md#correction-2026-12-26-background-people)). Custos por take e testes usam a coluna cega; na contagem estrita, um take
aproveitável custa US\$ 0,109 no `Wan 14B + Lightning` e US\$ 0,239 no `Hunyuan 1.5`. O LTX-2.5 não muda.

Matriz completa por cena (`s1_portrait`, `s2_hands`, `s3_walk`, `s4_night`), tempos por nó via
WebSocket (`Text Encoder` / `Sampler` / `VAE`) e loudness em LUFS (`ebur128`):
**[docs/study-v3-2026-12-22.md](study-v3-2026-12-22.md)**.

### O que muda quando se eliminam os confundidores

1. **A avaliação cega em movimento inverteu a impressão estática sobre o `Wan 2.2 TI2V-5B` (`0/12` observado, McNemar exato `p = 0,001` vs `LTX-2.5`):**
   Nas contact sheets paradas do v1/v2, o `Wan 5B` parecia um ótimo baseline barato. Assistido às
   cegas em movimento, **0 de 12 clipes** atingiu padrão comercial (IC 95% de Wilson `0–24%`;
   `8/12` com movimento/mãos quebrados). Mesmo no corte brando com câmera válida
   (`mov>=1 & cam>=1`: `3/12 = 25%`), ele sai a **US\$ 0,080 por take aceitável** — mais caro por
   take útil que o `LTX-2.5` e que o `Wan 14B + Lightning`.
2. **`LTX-2.5 distilled int8` combinou o topo de aprovação da amostra (`11/12 = 91,7%`, IC 95%
   `65–99%`) com vantagem de `4×` a `29×` em velocidade (US\$ 0,0052/take comercial):** único a
   fazer `3/3` comercial na caminhada de corpo inteiro com câmera lateral (`s3_walk`), `3/3` em
   retrato golden hour (`s1_portrait`) e noite de chuva (`s4_night`) e `2/3` comercial (`3/3`
   aceitável+) em mãos com xícara (`s2_hands`), gerando áudio estéreo nativo (`mediana
   -37,5 LUFS`).
3. **Com contagem prescritiva (`"Exactly one person in frame ... no other people"`), o sujeito principal
   não saiu duplicado em nenhum dos 43 clipes, mas `no other people` nem sempre foi obedecido:**
   7 clipes (6 do `Wan 14B + Lightning`, 1 do `Hunyuan`) têm estranhos ao fundo
   ([correção de 2026-12-26](study-v3-2026-12-22.md#correction-2026-12-26-background-people)).
   O `Wan 14B + Lightning` (que duplicava mulheres nos prompts livres v1) teve `5/6` comercial em planos
   fechados/médios (`s1_portrait`, `s2_hands`), mas falhou `0/3` em locomoção de corpo inteiro
   (`s3_walk`; McNemar bicaudal vs LTX-2.5 `p = 0,070`).
4. **`HunyuanVideo 1.5` (`5/7 = 71,4%`, IC 95% `36–92%`) é estatisticamente indistinguível do
   `LTX-2.5` em taxa de aprovação visual em `N=7` (`6/7` vs `5/7` nos pares comuns, `p = 1,00`),**
   ótimo em pele e luz noturna, porém a **US\$ 0,191 por take comercial** (`37×` o custo marginal
   do LTX-2.5).
5. **Comparando sessões ~575–586 W (`beach-v2` SDPA → `Study v3` `--use-sage-attention`), os
   tempos caíram 23% a 43%** (`Wan 5B` `144 → 111 s`, `Wan 14B Lightning` `246 → 151 s`,
   `Hunyuan 1.5` `1340 → 760 s`), com variação warm `< 1 s` (comparação entre sessões). Um
   [A/B posterior no mesmo host](attention-ab-protocol.md) mediu **−33%** no `Wan 14B Lightning`
   (`224 → 149 s`) e só **−5%** no `LTX-2.5` (`22,6 → 21,5 s`).
6. **3 das 4 ofertas RTX 5090 `verified` mais baratas na Vast.ai tinham corte silencioso de TDP
   (400 W, 450 W e 500 W):** barradas pelo pré-voo antes de incluirmos `"gpu_max_power": {"gte": 575}`
   direto em `scripts/pick_strict.py`.
7. **Custo marginal vs custo all-in da sessão:** na instância de produção do v3 (43 clipes), a
   geração pura somou **US\$ 1,58** (`US$ 1,5825` em `8.818 s`) e a conta liquidada da instância
   (com 17,4 min para baixar 118,15 GB) fechou em **US\$ 2,29** (**US\$ 0,053/clipe all-in**, ou
   **US\$ 0,109 por take comercial** somando os 4 modelos). Comparação simétrica com APIs em
   [docs/costs.md](costs.md).

---

## Rodadas exploratórias anteriores (v1 e v2 — PyTorch SDPA stock, 2026-12-21)

Mantidas integralmente como histórico que revelou os quatro confundidores corrigidos no v3:
- **Praia v2 ([docs/beach-v2-2026-12-21.md](beach-v2-2026-12-21.md)):** Porto Rico
  `verified` (~586 W, PyTorch SDPA, 8 clipes = 4 modelos × 2 seeds).
- **Noite v1 ([docs/night-2026-12-21.md](night-2026-12-21.md)):** Texas `deverified`
  (~585 W, PyTorch SDPA, 5 clipes incluindo `Wan A14B` 20 passos em `2355,3 s` vs `Lightning`
  `258,0 s` = `9,1×`).
- **Praia v1 ([docs/beach-2026-12-21.md](beach-2026-12-21.md)):** NJ (~417 W) + Itália
  (~582 W), 4 clipes.

## Limitações

- **Avaliador humano único e escopo T2V:** as 43 notas cegas do v3 foram atribuídas por um único
  avaliador de domínio (o autor, fotografia comercial/retoque); concordância entre múltiplos
  avaliadores e testes imagem→vídeo (I2V) são os próximos passos naturais.
- **Hiperparâmetros e quantizações padrão dos templates oficiais:** `int8` distilled 8+3 estágios
  no LTX-2.5, `fp8` + LoRA 4 passos no Wan A14B Lightning, `fp16` 20 passos no Wan 5B e Hunyuan
  1.5 (`1280×704` vs `1280×720`).
- **Tamanho amostral e poder estatístico:** `12` clipes nos modelos rápidos e `7` no Hunyuan
  separam `LTX-2.5` do `Wan 5B` (`11/12` vs `0/12`, McNemar `p = 0,001`), dão evidência sugestiva
  frente ao `Wan 14B + Lightning` (`p = 0,070`) e **não** separam `LTX-2.5` do `Hunyuan 1.5` em
  taxa de aprovação visual (`6/7` vs `5/7`, `p = 1,00`). As descrições qualitativas de defeitos
  foram anotadas pós-desblindagem.
- **Quatro cenas, não doze amostras independentes:** as 3 seeds de uma cena usam o mesmo prompt, então
  esses p-valores exageram a evidência. Contando cada cena uma vez, `LTX-2.5` vs `Wan 5B` dá `4` cenas a
  `0` (`p = 0,125`), e vs `Wan 14B + Lightning`, `2` a `0` (`p = 0,50`).
- **Cegamento e áudio:** nome, codec e som foram ocultados, mas só o brilho ainda separava os modelos em
  2 das 4 cenas. O volume do áudio foi medido; a qualidade e a sincronia, não.

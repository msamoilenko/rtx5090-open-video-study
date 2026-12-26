#!/bin/bash
set -u
M=/opt/workspace-internal/ComfyUI/models
rm -f /root/bench/dl_FAILED
mkdir -p /root/bench/results "$M/diffusion_models" "$M/text_encoders" "$M/vae" "$M/loras" "$M/latent_upscale_models"

W=https://huggingface.co/Comfy-Org/Wan-2.2/resolve/main/split_files
H=https://huggingface.co/Comfy-Org/Hunyuan-Video-1.5/resolve/main/split_files
# LTX-2.5 is governed by the LTX-2.x Community License (https://huggingface.co/Lightricks/LTX-2.5).
# Review and accept the upstream licence first, then export LTX_CONFIRM_LICENSE=1
# (and optionally LTX_BASE_URL / HF_TOKEN if pulling from an authenticated endpoint).
L="${LTX_BASE_URL:-https://huggingface.co/comfyicu/LTX-2.5/resolve/main}"

dl() {
  local url="$1" dest="$2" name
  name=$(basename "$dest")
  if [ -s "$dest" ]; then echo "skip $name"; return; fi
  echo "$(date -u +%T) START $name"
  if [ -n "${HF_TOKEN:-}" ]; then
    wget -q -c --tries=20 --read-timeout=60 --timeout=30 --header="Authorization: Bearer $HF_TOKEN" -O "$dest.part" "$url"
  else
    wget -q -c --tries=20 --read-timeout=60 --timeout=30 -O "$dest.part" "$url"
  fi
  local rc=$?
  if [ $rc -eq 0 ]; then mv "$dest.part" "$dest"; rc=$?; fi
  if [ $rc -ne 0 ]; then echo "$name" >> /root/bench/dl_FAILED; fi
  echo "$(date -u +%T) rc=$rc END $name size=$(stat -c%s "$dest.part" 2>/dev/null || stat -c%s "$dest" 2>/dev/null)"
}

chain_wan5() {
  dl "$W/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors" "$M/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors"
  dl "$W/vae/wan2.2_vae.safetensors" "$M/vae/wan2.2_vae.safetensors"
}
chain_umt5() {
  dl "$W/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors" "$M/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"
}
chain_wan14() {
  dl "$W/diffusion_models/wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors" "$M/diffusion_models/wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors"
  dl "$W/diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors" "$M/diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors"
  dl "$W/vae/wan_2.1_vae.safetensors" "$M/vae/wan_2.1_vae.safetensors"
  for n in high low; do
    f="wan2.2_t2v_lightx2v_4steps_lora_v1.1_${n}_noise.safetensors"
    dl "$W/loras/$f" "$M/loras/$f"
  done
}
chain_hy() {
  dl "$H/diffusion_models/hunyuanvideo1.5_720p_t2v_fp16.safetensors" "$M/diffusion_models/hunyuanvideo1.5_720p_t2v_fp16.safetensors"
  dl "$H/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors" "$M/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors"
  dl "$H/text_encoders/byt5_small_glyphxl_fp16.safetensors" "$M/text_encoders/byt5_small_glyphxl_fp16.safetensors"
  dl "$H/vae/hunyuanvideo15_vae_fp16.safetensors" "$M/vae/hunyuanvideo15_vae_fp16.safetensors"
}
chain_h3() {
  local B=https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main f
  for f in diffusion_models/minimax_h3_fl2va_pruned_int8_convrot text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq \
           vae/minimax_h3_video_vae_int8_convrot vae/minimax_h3_audio_vae_fp32 \
           loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16; do
    dl "$B/$f.safetensors" "$M/$f.safetensors"
  done
}
chain_ltx() {
  if [ "${LTX_CONFIRM_LICENSE:-0}" != "1" ]; then
    echo "SKIP LTX-2.5: accept the LTX-2.x Community License at https://huggingface.co/Lightricks/LTX-2.5 and set LTX_CONFIRM_LICENSE=1"
    echo "LTX licence not confirmed" >> /root/bench/dl_FAILED
    return 1
  fi
  dl "$L/diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors" "$M/diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors"
  dl "$L/text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors" "$M/text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors"
  dl "$L/vae/ltx-2.5-video-vae-bf16.safetensors" "$M/vae/ltx-2.5-video-vae-bf16.safetensors"
  dl "$L/vae/ltx-2.5-audio-vae-bf16.safetensors" "$M/vae/ltx-2.5-audio-vae-bf16.safetensors"
  dl "$L/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors" "$M/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"
}

# Subset to download; the default is every Study v3 model.
WANT=" ${DL_MODELS:-wan5b wan14b_lightning hunyuan15 ltx25} "
case "$WANT" in *" wan"*) chain_umt5 > /root/bench/dl_umt5.log 2>&1 & ;; esac
case "$WANT" in *" wan5b "*) chain_wan5 > /root/bench/dl_wan5.log 2>&1 & ;; esac
case "$WANT" in *" wan14b_lightning "*) chain_wan14 > /root/bench/dl_wan14.log 2>&1 & ;; esac
case "$WANT" in *" hunyuan15 "*) chain_hy > /root/bench/dl_hy.log 2>&1 & ;; esac
case "$WANT" in *" ltx25 "*) chain_ltx > /root/bench/dl_ltx.log 2>&1 & ;; esac
case "$WANT" in *" minimax_h3"*) chain_h3 > /root/bench/dl_h3.log 2>&1 & ;; esac
wait
echo "$(date -u +%T) ALL_DONE" > /root/bench/dl_DONE
[ ! -s /root/bench/dl_FAILED ]

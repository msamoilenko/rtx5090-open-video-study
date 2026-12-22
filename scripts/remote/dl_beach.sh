#!/bin/bash
set -u
M=/opt/workspace-internal/ComfyUI/models
mkdir -p /root/bench/results "$M/diffusion_models" "$M/text_encoders" "$M/vae" "$M/loras" "$M/latent_upscale_models"

W=https://huggingface.co/Comfy-Org/Wan-2.2/resolve/main/split_files
# LTX-2.5 is governed by the LTX-2.x Community License (https://huggingface.co/Lightricks/LTX-2.5).
# Review and accept the upstream licence first, then export LTX_CONFIRM_LICENSE=1.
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
  if [ $rc -eq 0 ]; then mv "$dest.part" "$dest"; fi
  echo "$(date -u +%T) rc=$rc END $name size=$(stat -c%s "$dest.part" 2>/dev/null || stat -c%s "$dest" 2>/dev/null)"
}
chain1() {
  if [ "${LTX_CONFIRM_LICENSE:-0}" != "1" ]; then
    echo "SKIP LTX-2.5: accept the LTX-2.x Community License at https://huggingface.co/Lightricks/LTX-2.5 and set LTX_CONFIRM_LICENSE=1"
    return 1
  fi
  dl "$L/diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors" "$M/diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors"
  dl "$L/vae/ltx-2.5-video-vae-bf16.safetensors" "$M/vae/ltx-2.5-video-vae-bf16.safetensors"
  dl "$L/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors" "$M/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"
  dl "$L/vae/ltx-2.5-audio-vae-bf16.safetensors" "$M/vae/ltx-2.5-audio-vae-bf16.safetensors"
}
chain2() {
  if [ "${LTX_CONFIRM_LICENSE:-0}" = "1" ]; then
    dl "$L/text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors" "$M/text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors"
  fi
  dl "$W/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors" "$M/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"
}
chain3() {
  dl "$W/diffusion_models/wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors" "$M/diffusion_models/wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors"
  dl "$W/diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors" "$M/diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors"
}
chain4() {
  dl "$W/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors" "$M/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors"
  dl "$W/vae/wan2.2_vae.safetensors" "$M/vae/wan2.2_vae.safetensors"
  dl "$W/vae/wan_2.1_vae.safetensors" "$M/vae/wan_2.1_vae.safetensors"
  dl "$W/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors" "$M/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors"
  dl "$W/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors" "$M/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors"
}
chain1 > /root/bench/dl_b1.log 2>&1 &
chain2 > /root/bench/dl_b2.log 2>&1 &
chain3 > /root/bench/dl_b3.log 2>&1 &
chain4 > /root/bench/dl_b4.log 2>&1 &
wait
echo "$(date -u +%T) ALL_DONE" > /root/bench/dl_beach_DONE

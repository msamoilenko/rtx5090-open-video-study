#!/bin/bash
set -u
M=/opt/workspace-internal/ComfyUI/models
mkdir -p /root/bench/results "$M/diffusion_models" "$M/text_encoders" "$M/vae"
H=https://huggingface.co/Comfy-Org/Hunyuan-Video-1.5/resolve/main/split_files
dl() { local url="$1" dest="$2" name; name=$(basename "$dest"); if [ -s "$dest" ]; then echo "skip $name"; return; fi; echo "$(date -u +%T) START $name"; wget -q -c --tries=20 --read-timeout=60 --timeout=30 -O "$dest.part" "$url"; local rc=$?; if [ $rc -eq 0 ]; then mv "$dest.part" "$dest"; fi; echo "$(date -u +%T) rc=$rc END $name $(stat -c%s "$dest" 2>/dev/null)"; }
dl "$H/diffusion_models/hunyuanvideo1.5_720p_t2v_fp16.safetensors" "$M/diffusion_models/hunyuanvideo1.5_720p_t2v_fp16.safetensors" > /root/bench/dlh_1.log 2>&1 &
dl "$H/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors" "$M/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors" > /root/bench/dlh_2.log 2>&1 &
dl "$H/text_encoders/byt5_small_glyphxl_fp16.safetensors" "$M/text_encoders/byt5_small_glyphxl_fp16.safetensors" > /root/bench/dlh_3.log 2>&1 &
dl "$H/vae/hunyuanvideo15_vae_fp16.safetensors" "$M/vae/hunyuanvideo15_vae_fp16.safetensors" > /root/bench/dlh_4.log 2>&1 &
wait
echo "$(date -u +%T) ALL_DONE" > /root/bench/dl_hunyuan_DONE

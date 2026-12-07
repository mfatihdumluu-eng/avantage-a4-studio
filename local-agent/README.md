# AVANTAGE Local Agent (test branch)

1. Install RealESRGAN_x4plus.safetensors from https://huggingface.co/Comfy-Org/Real-ESRGAN_repackaged/resolve/main/RealESRGAN_x4plus.safetensors into the configured ComfyUI models/upscale_models directory. Refresh/restart ComfyUI.
2. Run ComfyUI locally. Determine its actual HTTP port (default 8188; Desktop may differ).
3. In Terminal run:
   python3 avantage_comfy_agent.py --origin https://YOUR-STUDIO-HOST --comfy-port 8188
   Replace the origin with the exact HTTPS origin of the test studio, without path or trailing slash, and the port with the actual ComfyUI port.
4. Copy the temporary token printed in Terminal to the test studio's image editor > Yerel AI · ComfyUI. Click Bağlantıyı test et, then AI ile kaliteyi artır (4×).
5. Allow browser local-network access if prompted. If the browser blocks loopback access, use the ComfyUI interface manually and upload the exported PNG.
 
The bridge listens only on 127.0.0.1:8765, checks the exact origin and a random per-run token, and exposes only health and a fixed upscale workflow. Do not expose it to the internet. This works only in the browser on the same Mac as the agent, not other stores' computers. A remote job queue is not implemented. Input is capped at 1024 px on the longest side and flattened to white for the AI workflow; the original is retained in the editor for undo. Full-resolution PNG is available separately; existing poster/archive optimization caps longest side at 2400 px. Upscaling may alter fine print. No end-to-end Mac/browser test has been performed. ComfyUI stores input and output files locally. Close the agent with Ctrl+C. Main branch is unchanged.

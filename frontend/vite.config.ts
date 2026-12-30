import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // host: reachable from the phone over Tailscale (http://<tailscale ip>:5173)
  server: { host: true, proxy: { '/api': 'http://localhost:8000' } },
})

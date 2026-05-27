import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8777',
        changeOrigin: true,
        timeout: 60000, // 增加超时时间
        proxyTimeout: 60000
      },
      '/ws': {
        target: 'ws://localhost:8777',
        ws: true,
        changeOrigin: true,
        timeout: 60000,
        // 添加WebSocket特定配置
        configure: (proxy, options) => {
          proxy.on('error', (err, req, res) => {
            console.log('WebSocket proxy error:', err);
          });
          proxy.on('proxyReq', (proxyReq, req, res) => {
            console.log('WebSocket proxy request:', req.url);
          });
          proxy.on('open', (proxySocket) => {
            console.log('WebSocket proxy connection opened');
            proxySocket.on('error', (err) => {
              console.log('WebSocket proxy socket error:', err);
            });
          });
        }
      }
    }
  }
})

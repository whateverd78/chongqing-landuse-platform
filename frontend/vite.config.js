import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发期代理：
//   /api        → Flask 后端（http://127.0.0.1:5000/api/...）
//   /static     → Flask 后端静态目录（概览 PNG / 边界 GeoJSON）
//   /geoserver  → GeoServer（http://127.0.0.1:8080/geoserver/...）
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    watch: {
      // DSH 编辑文件时会在源目录旁生成临时目录；Vite 监听这些临时文件会 EBUSY
      ignored: ['**/*.tmpdir/**', '**/*.tmpdir', '**/.edge-tmp*/**', '**/*.tmp']
    },
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:5000',
        changeOrigin: true
      },
      '/static': {
        target: 'http://127.0.0.1:5000',
        changeOrigin: true
      },
      '/geoserver': {
        target: 'http://127.0.0.1:8080/geoserver',
        changeOrigin: true,
        // 去掉 /geoserver 前缀，避免拼接成 /geoserver/geoserver/...
        rewrite: (path) => path.replace(/^\/geoserver/, '')
      }
    }
  }
})

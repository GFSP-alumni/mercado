import { defineConfig } from 'vite'
export default defineConfig({server: { proxy: { '/api/products': { target:'http://localhost:8002', rewrite: p => p.replace('/api/products','/products') }, '/api/sales': { target:'http://localhost:8001', rewrite: p=>p.replace('/api/sales','/sales') } } }})

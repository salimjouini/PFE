import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
const proxy = {
  '/api/products': {target:'http://127.0.0.1:8002',changeOrigin:true,rewrite:path=>path.replace(/^\/api/,'')},
  '/api/orders': {target:'http://127.0.0.1:8003',changeOrigin:true,rewrite:path=>path.replace(/^\/api/,'')}
};
export default defineConfig({plugins:[react()],server:{proxy},preview:{proxy}});

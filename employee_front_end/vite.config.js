import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
const proxy = {'/api/employee':{target:'http://127.0.0.1:8001',changeOrigin:true}};
export default defineConfig({plugins:[react()],server:{host:'127.0.0.1',port:5173,strictPort:true,proxy},preview:{port:5173,proxy}});

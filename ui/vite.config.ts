import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Vite-konfigurationen. React-pluginet ger snabb HMR under utveckling.
// server.port = 7860 så /start-skillen pekar på samma adress som tidigare.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 7860,
  },
})

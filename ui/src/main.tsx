import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.tsx'
import './index.css'

// Startpunkten: montera <App/> i #root. StrictMode är ett utvecklingsläge som
// hjälper till att hitta vanliga misstag (påverkar inte produktionsbygget).
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)

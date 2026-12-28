import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import QueryPage from './pages/QueryPage'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryPage />
  </StrictMode>,
)

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import './index.css'
import App from './App.tsx'
import { ThemeProvider } from './context/ThemeContext'
import { CalendarProvider } from './context/CalendarContext'
import { AuthProvider } from './context/AuthContext'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <ThemeProvider>
        <CalendarProvider>
          <AuthProvider>
            <App />
          </AuthProvider>
        </CalendarProvider>
      </ThemeProvider>
    </BrowserRouter>
  </StrictMode>,
)



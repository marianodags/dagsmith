import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { takeToken } from './api'
import { App } from './App'
import './index.css'
import { applyMotion } from './motion'

async function start() {
  await takeToken()
  applyMotion()
  createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
}

void start()

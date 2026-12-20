import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import './index.css'

// Earlier builds cached Supabase API responses in the service worker. Drop that
// leftover cache once so no stale/private data stays in users' browsers.
if (typeof caches !== 'undefined') caches.delete('supabase-cache').catch(() => {})

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)

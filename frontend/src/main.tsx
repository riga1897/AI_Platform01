import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import App from './App';
import { AuthProvider } from './auth/AuthContext';
import { ROUTER_FUTURE_FLAGS } from './config/routerFuture';
import { initSentryFromEnv } from './sentry';
import './index.css';

initSentryFromEnv(import.meta.env);

// Маршруты объявлены в App.tsx через <Routes>; data API (createBrowserRouter) не используется.
ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter future={ROUTER_FUTURE_FLAGS}>
      <AuthProvider>
        <App />
        <Toaster position="top-right" />
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>,
);

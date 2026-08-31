import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter } from 'react-router-dom';
import './styles/global.css';
import App from './App.tsx';
import { registerSW } from 'virtual:pwa-register';

// Registers `sw.ts`, whose own cache scope is deliberately narrow --
// `Today` and the app-shell chrome only (see sw.ts's module docstring).
registerSW({ immediate: true });

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Server state lives only in React Query's cache (this project's
      // own rule: never mirror a fold into a client store) -- a short
      // stale time keeps folded numbers close to fresh without
      // re-fetching on every render.
      staleTime: 10_000,
      retry: 1,
    },
  },
});

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);

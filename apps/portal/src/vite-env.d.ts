/// <reference types="vite/client" />

declare global {
  interface Window {
    __PORTAL_CONFIG__?: {
      API_BASE_URL?: string;
      GOOGLE_CLIENT_ID?: string;
      VITE_LEAFLET_TILE_ATTRIBUTION?: string;
      VITE_LEAFLET_TILE_URL?: string;
    };
    google?: {
      accounts?: {
        id?: {
          initialize: (options: {
            client_id: string;
            callback: (response: { credential: string }) => void;
          }) => void;
          renderButton: (
            element: HTMLElement | null,
            options: {
              theme?: string;
              size?: string;
              text?: string;
              shape?: string;
              width?: number;
            },
          ) => void;
        };
      };
    };
  }
}

export {};

import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'com.ogmit.notes',
  appName: 'O-GMIT Notes',
  webDir: 'src',

  // Server configuration for development
  server: {
    // In production, use bundled assets
    // For dev, can point to local server:
    // url: 'http://192.168.1.200:8030',
    cleartext: true,  // Allow HTTP for local dev
  },

  // iOS specific configuration
  ios: {
    contentInset: 'automatic',
    preferredContentMode: 'mobile',
    scheme: 'ogmit-notes',
  },

  // Android specific configuration
  android: {
    allowMixedContent: true,  // For dev with HTTP API
  },

  // Plugins configuration
  plugins: {
    SplashScreen: {
      launchShowDuration: 2000,
      launchAutoHide: true,
      backgroundColor: '#1a1a2e',
      androidScaleType: 'CENTER_CROP',
      showSpinner: false,
    },
    StatusBar: {
      style: 'dark',
      backgroundColor: '#1a1a2e',
    },
    Keyboard: {
      resize: 'body',
      resizeOnFullScreen: true,
    },
    CapacitorSQLite: {
      iosDatabaseLocation: 'Library/CapacitorDatabase',
      iosIsEncryption: false,
      androidIsEncryption: false,
    },
  },
};

export default config;

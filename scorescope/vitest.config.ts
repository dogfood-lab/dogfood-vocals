import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    exclude: [
      'node_modules/**',
      'dist/**',
      'src/engine/coreEngine.test.ts',
      'src/engine/calibrationBenchmark.test.ts',
      'src/engine/glitchDetection.test.ts',
      'src/engine/vibratoScorecard.test.ts',
      'src/engine/assetLoader.test.ts',
      'src/playbackTimeStore.test.ts',
    ],
  },
});

// @ts-check
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import tailwindcss from '@tailwindcss/vite';

// https://astro.build/config
export default defineConfig({
  site: 'https://dogfood-lab.github.io',
  base: '/dogfood-vocals',
  integrations: [
    starlight({
      title: 'dogfood-vocals',
      description:
        'Open-source vocal craft benchmark lab: Bel Canto mechanics drills (M01-M07), public-domain standards (S01-S04), 3-staff sheet-music diffing, sub-50 ms SVS glitch forensics, and 5-lens ScoreScope.',
      logo: {
        src: './src/assets/logo.png',
        alt: 'dogfood-vocals',
        href: '/dogfood-vocals/',
        replacesTitle: false,
      },
      disable404Route: true,
      social: [
        { icon: 'github', label: 'GitHub', href: 'https://github.com/dogfood-lab/dogfood-vocals' },
      ],
      sidebar: [
        {
          label: 'Handbook',
          items: [
            'handbook',
            'handbook/getting-started',
            'handbook/drills-and-standards',
            'handbook/vocal-critic-and-glitch-scan',
            'handbook/scorescope',
            'handbook/pattern-database',
            'handbook/monographs',
            'handbook/reference',
            'handbook/security',
          ],
        },
      ],
      customCss: ['./src/styles/starlight-custom.css'],
    }),
  ],
  vite: {
    plugins: [tailwindcss()],
  },
});

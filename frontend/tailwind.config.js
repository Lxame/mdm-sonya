/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        dm: {
          navy: '#0B1324',
          navyHover: '#16223C',
          blue: '#0073E6',
          blueDark: '#005BB8',
          green: '#10B981',
          bg: '#F4F6FA',
        },
      },
    },
  },
  plugins: [],
};

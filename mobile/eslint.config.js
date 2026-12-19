import js from '@eslint/js';
import react from 'eslint-plugin-react';
import reactNative from 'eslint-plugin-react-native';
import security from 'eslint-plugin-security';

export default [
  { ignores: ['node_modules/**', 'android/**', 'ios/**', 'android-native/**'] },
  {
    files: ['**/*.js', '**/*.jsx'],
    languageOptions: {
      ecmaVersion: 2024,
      sourceType: 'module',
      parserOptions: { ecmaFeatures: { jsx: true } },
      globals: {
        globalThis: 'readonly',
        URL: 'readonly',
        URLSearchParams: 'readonly',
        Buffer: 'readonly',
        Text: 'readonly',
        Date: 'readonly',
        AbortController: 'readonly',
        fetch: 'readonly',
        setInterval: 'readonly',
        clearInterval: 'readonly',
        setTimeout: 'readonly',
        clearTimeout: 'readonly',
      },
    },
    plugins: { react, 'react-native': reactNative, security },
    rules: {
      ...js.configs.recommended.rules,
      ...react.configs.recommended.rules,
      'no-unused-vars': ['error', {
        caughtErrors: 'all',
        caughtErrorsIgnorePattern: '^_',
      }],
      'react-native/no-unused-styles': 'error',
      'react/react-in-jsx-scope': 'off',
      'react/prop-types': 'off',
      'react-native/no-inline-styles': 'off',
      'security/detect-object-injection': 'off',
    },
    settings: { react: { version: 'detect' } },
  },
  {
    files: ['tests-ui/**/*.test.jsx'],
    languageOptions: {
      globals: {
        jest: 'readonly',
        describe: 'readonly',
        beforeEach: 'readonly',
        afterEach: 'readonly',
        beforeAll: 'readonly',
        afterAll: 'readonly',
        test: 'readonly',
        expect: 'readonly',
      },
    },
  },
];

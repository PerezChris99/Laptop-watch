module.exports = {
  preset: '@react-native/jest-preset',
  testEnvironment: 'node',
  testMatch: ['**/tests-ui/**/*.test.jsx'],
  clearMocks: true,
  restoreMocks: true,
  moduleFileExtensions: ['js','jsx','json'],
};

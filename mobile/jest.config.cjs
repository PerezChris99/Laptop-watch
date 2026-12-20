module.exports = {
  preset: '@react-native/jest-preset',
  testEnvironment: 'node',
  testMatch: ['**/tests-ui/**/*.test.jsx'],
  transform: {
    '^.+\\.[jt]sx?$': 'babel-jest',
  },
  transformIgnorePatterns: [
    'node_modules/(?!((jest-)?react-native|@react-native|@react-native-community|react-native-[^/]+|@op-engineering)/)',
  ],
  clearMocks: true,
  restoreMocks: true,
  moduleFileExtensions: ['js', 'jsx', 'json'],
};

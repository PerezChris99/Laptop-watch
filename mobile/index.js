import 'react-native-get-random-values';
import 'react-native-url-polyfill/auto';
import React from 'react';
import { AppRegistry } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import App from './src/App.jsx';
import app from './app.json';

function Root() {
  return React.createElement(SafeAreaProvider, null, React.createElement(App));
}
AppRegistry.registerComponent(app.name, () => Root);

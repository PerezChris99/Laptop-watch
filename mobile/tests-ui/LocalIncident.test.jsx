import { AppState, NativeModules, Platform } from 'react-native';
import { iosIncidentAlertsAvailable, notifyVerifiedIncident } from '../src/notifications/localIncident.js';

jest.mock('react-native', () => ({
  AppState: { currentState: 'active' },
  NativeModules: { LaptopWatchPinnedTransport: { notifyVerifiedIncident: jest.fn() } },
  Platform: { OS: 'ios' },
}));

describe('iPhone verified incident sounds', () => {
  beforeEach(() => {
    Platform.OS = 'ios';
    AppState.currentState = 'active';
    jest.clearAllMocks();
  });

  test('new signed incident ID only invokes native local delivery on iOS', async () => {
    NativeModules.LaptopWatchPinnedTransport.notifyVerifiedIncident.mockResolvedValue(true);
    expect(iosIncidentAlertsAvailable()).toBe(true);
    expect(await notifyVerifiedIncident(42)).toBe(true);
    expect(NativeModules.LaptopWatchPinnedTransport.notifyVerifiedIncident).toHaveBeenCalledWith(42);
  });

  test('history cursor is never a sound alert without a valid ID', async () => {
    expect(await notifyVerifiedIncident(0)).toBe(false);
    expect(await notifyVerifiedIncident(-7)).toBe(false);
    expect(await notifyVerifiedIncident(Number.MAX_SAFE_INTEGER + 1)).toBe(false);
    expect(NativeModules.LaptopWatchPinnedTransport.notifyVerifiedIncident).not.toHaveBeenCalled();
  });

  test('background and Android never trigger iPhone local notification', async () => {
    AppState.currentState = 'background';
    expect(await notifyVerifiedIncident(99)).toBe(false);
    AppState.currentState = 'active';
    Platform.OS = 'android';
    expect(await notifyVerifiedIncident(99)).toBe(false);
    expect(NativeModules.LaptopWatchPinnedTransport.notifyVerifiedIncident).not.toHaveBeenCalled();
  });

  test('native failure never claims a delivered incident notification', async () => {
    NativeModules.LaptopWatchPinnedTransport.notifyVerifiedIncident.mockRejectedValue(new Error('denied'));
    expect(await notifyVerifiedIncident(12)).toBe(false);
  });
});

import React, {useEffect, useRef} from 'react';
import {
  StatusBar,
  Linking,
  SafeAreaView,
  StyleSheet,
  LogBox,
} from 'react-native';
import {
  NavigationContainer,
  NavigationContainerRef,
  DefaultTheme,
  DarkTheme,
} from '@react-navigation/native';
import {SafeAreaProvider} from 'react-native-safe-area-context';
import {useAppStore} from './src/store';
import {RootNavigator} from './src/navigation/RootNavigator';
import type {RootStackParamList, PaymentSession} from './src/types';
import {parseUpiUri, detectSource} from './src/utils/upi';
import {parseRazorpayLink} from './src/services/razorpay';
import {figmentApi} from './src/api/client';

// Ignore non-critical development warnings
LogBox.ignoreLogs(['ViewPropTypes will be removed', 'Sending `onAnimatedValueUpdate`']);

export const navigationRef =
  React.createRef<NavigationContainerRef<RootStackParamList>>();

export default function App(): React.JSX.Element {
  const {theme} = useAppStore();

  useEffect(() => {
    // Initial backend connectivity check
    figmentApi.checkConnection();

    // Handle deep links when app is launched from an external link
    const handleInitialUrl = async () => {
      try {
        const url = await Linking.getInitialURL();
        if (url) {
          handleIncomingDeepLink(url);
        }
      } catch {
        // Ignore link parsing errors on initial launch
      }
    };

    handleInitialUrl();

    // Listen to incoming deep links while app is running
    const subscription = Linking.addEventListener('url', ({url}) => {
      handleIncomingDeepLink(url);
    });

    return () => {
      subscription.remove();
    };
  }, []);

  const handleIncomingDeepLink = (url: string) => {
    if (!url) return;

    // 1. Razorpay links
    const rzp = parseRazorpayLink(url);
    if (rzp.isValidRazorpay) {
      const session: PaymentSession = {
        receiverVpa: rzp.data.pa || 'razorpay.merchant@icici',
        receiverName: rzp.data.pn || 'Razorpay Merchant',
        merchantName: rzp.data.pn || 'Razorpay Merchant',
        amount: rzp.data.am ? parseFloat(rzp.data.am) : 100.0,
        note: rzp.data.tn || 'Razorpay Link Payment',
        source: 'payment_link',
        qrSource: null,
        linkDomain: rzp.linkDomain,
      };

      navigationRef.current?.navigate('PaymentReview', {session});
      return;
    }

    // 2. Direct UPI intent link (upi://pay?...)
    const upiData = parseUpiUri(url);
    if (upiData && upiData.pa) {
      const session: PaymentSession = {
        receiverVpa: upiData.pa,
        receiverName: upiData.pn || upiData.pa.split('@')[0] || 'UPI Merchant',
        merchantName: upiData.pn || upiData.pa.split('@')[0] || 'UPI Merchant',
        amount: upiData.am ? parseFloat(upiData.am) : 100.0,
        note: upiData.tn || 'UPI Intent Payment',
        source: detectSource(url),
        qrSource: null,
        linkDomain: null,
      };

      navigationRef.current?.navigate('PaymentReview', {session});
    }
  };

  const navTheme = theme.dark
    ? {
        ...DarkTheme,
        colors: {
          ...DarkTheme.colors,
          background: theme.colors.background,
          card: theme.colors.surface,
          text: theme.colors.text,
          border: theme.colors.border,
          primary: theme.colors.primary,
        },
      }
    : {
        ...DefaultTheme,
        colors: {
          ...DefaultTheme.colors,
          background: theme.colors.background,
          card: theme.colors.surface,
          text: theme.colors.text,
          border: theme.colors.border,
          primary: theme.colors.primary,
        },
      };

  return (
    <SafeAreaProvider>
      <StatusBar
        barStyle={theme.dark ? 'light-content' : 'dark-content'}
        backgroundColor={theme.colors.background}
      />
      <SafeAreaView style={[styles.safeArea, {backgroundColor: theme.colors.background}]}>
        <NavigationContainer ref={navigationRef} theme={navTheme}>
          <RootNavigator />
        </NavigationContainer>
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
  },
});

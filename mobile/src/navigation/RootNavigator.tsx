import React from 'react';
import {createNativeStackNavigator} from '@react-navigation/native-stack';
import type {RootStackParamList} from '../types';
import {BottomTabNavigator} from './BottomTabNavigator';
import {PayManualScreen} from '../screens/PayManualScreen';
import {PaymentLinkScreen} from '../screens/PaymentLinkScreen';
import {PaymentReviewScreen} from '../screens/PaymentReviewScreen';
import {DecisionScreen} from '../screens/DecisionScreen';
import {TransactionDetailScreen} from '../screens/TransactionDetailScreen';
import {DeveloperScreen} from '../screens/DeveloperScreen';

const Stack = createNativeStackNavigator<RootStackParamList>();

export const RootNavigator: React.FC = () => {
  return (
    <Stack.Navigator
      initialRouteName="MainTabs"
      screenOptions={{
        headerShown: false,
        animation: 'slide_from_right',
      }}>
      <Stack.Screen name="MainTabs" component={BottomTabNavigator} />
      <Stack.Screen name="PayManual" component={PayManualScreen} />
      <Stack.Screen name="PaymentLink" component={PaymentLinkScreen} />
      <Stack.Screen name="PaymentReview" component={PaymentReviewScreen} />
      <Stack.Screen name="Decision" component={DecisionScreen} />
      <Stack.Screen name="TransactionDetail" component={TransactionDetailScreen} />
      <Stack.Screen name="Developer" component={DeveloperScreen} />
    </Stack.Navigator>
  );
};

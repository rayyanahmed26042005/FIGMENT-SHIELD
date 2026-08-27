import axios, {AxiosInstance} from 'axios';
import {useAppStore} from '../store';
import type {FraudAnalysisResponse, TransactionRequest, HealthResponse} from '../types';

class FigmentApi {
  private getClient(): AxiosInstance {
    const {backendUrl} = useAppStore.getState();
    return axios.create({
      baseURL: backendUrl.replace(/\/$/, ''),
      timeout: 10000,
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
    });
  }

  async analyzeTransaction(payload: TransactionRequest): Promise<FraudAnalysisResponse> {
    const client = this.getClient();
    const response = await client.post<FraudAnalysisResponse>('/api/v1/analyze', payload);
    return response.data;
  }

  async reportFraud(
    transactionId: string,
    fraudScenario: string = 'USER_REPORTED_SCAM',
    interaction?: TransactionRequest['interaction'],
  ): Promise<{status: string; report_id?: string}> {
    const client = this.getClient();
    const response = await client.post('/api/v1/report-fraud', {
      transaction_id: transactionId,
      fraud_scenario: fraudScenario,
      user_confirmed: true,
      interaction: interaction || {
        confirmation_dwell_time_ms: 2500,
        amount_entry_duration_ms: 2000,
        largest_pause_during_amount_entry_ms: 500,
        amount_edit_count: 0,
        recipient_change_count: 0,
        back_navigation_count: 0,
        retry_attempt_count: 0,
        warning_dismissed: false,
        recipient_verified_before_payment: false,
      },
    });
    return response.data;
  }

  async getHealth(): Promise<HealthResponse> {
    const client = this.getClient();
    const response = await client.get<HealthResponse>('/health');
    return response.data;
  }

  async getTransaction(transactionId: string): Promise<Record<string, unknown>> {
    const client = this.getClient();
    const response = await client.get(`/api/v1/transaction/${encodeURIComponent(transactionId)}`);
    return response.data;
  }

  async getUserProfile(userId: string): Promise<Record<string, unknown>> {
    const client = this.getClient();
    const response = await client.get(`/api/v1/user/${encodeURIComponent(userId)}`);
    return response.data;
  }

  async checkConnection(): Promise<{online: boolean; latencyMs: number; health?: HealthResponse}> {
    const start = Date.now();
    try {
      const health = await this.getHealth();
      const latencyMs = Date.now() - start;
      useAppStore.getState().setBackendOnline(true);
      useAppStore.getState().setHealthData(health);
      return {online: true, latencyMs, health};
    } catch {
      useAppStore.getState().setBackendOnline(false);
      useAppStore.getState().setHealthData(null);
      return {online: false, latencyMs: Date.now() - start};
    }
  }
}

export const figmentApi = new FigmentApi();

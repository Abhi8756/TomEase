import axios from 'axios';
import { useStore } from '../store';
import * as SecureStore from 'expo-secure-store';

// Production by default. For local development set EXPO_PUBLIC_API_URL to
// http://<your computer's IP>:8000 before starting Expo.
export const API_URL = process.env.EXPO_PUBLIC_API_URL || 'https://tomease.onrender.com';

const api = axios.create({
  baseURL: API_URL,
  timeout: 60000, // free hosting can be slow to answer after a restart
});

// Add token to requests
api.interceptors.request.use(async (config) => {
  const token = await SecureStore.getItemAsync('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// When the access token expires, use the refresh token once; otherwise sign out.
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const request = error.config;
    const isAuthCall = /\/auth\/(login|register)/.test(request?.url ?? '');
    if (error.response?.status !== 401 || isAuthCall) {
      return Promise.reject(error);
    }

    const refreshToken = await SecureStore.getItemAsync('refresh_token');
    if (refreshToken && !request.retried) {
      try {
        const { data } = await axios.post(`${API_URL}/auth/refresh`, { refresh_token: refreshToken });
        await SecureStore.setItemAsync('access_token', data.access_token);
        await SecureStore.setItemAsync('refresh_token', data.refresh_token);
        request.retried = true;
        request.headers.Authorization = `Bearer ${data.access_token}`;
        return api.request(request);
      } catch (refreshError: any) {
        // No network: keep the session and let the user try again.
        if (!refreshError.response) return Promise.reject(error);
      }
    }
    await useStore.getState().logout();
    return Promise.reject(error);
  }
);

export default api;

export interface PredictionResult {
  scan_id: string;
  disease: string;
  confidence: number;
  confidence_calibrated: number;
  gradcam_url: string;
  severity?: string;
  recommendations: string[];
  cause?: string;
  prevention?: string[];
  remedy?: string;
  remedy_natural?: string[];
  remedy_chemical?: string[];
  sources?: Array<{
    id: string;
    citation: string;
    page?: string;
  }>;
  confidence_note?: string;
  requires_human_review?: boolean;
  is_reliable: boolean;
  warning?: string;
  timestamp: string;
  image_uri?: string;
}

export async function predictDisease(imageUri: string, plotId?: string): Promise<PredictionResult> {
  try {
    const formData = new FormData();
    
    // @ts-ignore - React Native FormData handles files differently
    formData.append('file', {
      uri: imageUri,
      type: 'image/jpeg',
      name: 'leaf.jpg',
    });

    if (plotId) {
      formData.append('plot_id', plotId);
    }

    const response = await api.post('/predict', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });

    return response.data;
  } catch (error: any) {
    if (error.response) {
      throw new Error(error.response.data.detail || 'Server error');
    } else if (error.request) {
      throw new Error('Network error - please check your connection');
    } else {
      throw new Error('Failed to process image');
    }
  }
}

export async function getModelInfo() {
  try {
    const response = await api.get('/model/info');
    return response.data;
  } catch (error) {
    console.error('Failed to fetch model info:', error);
    return null;
  }
}

export async function checkHealth() {
  try {
    const response = await api.get('/health');
    return response.data.status === 'healthy';
  } catch (error) {
    return false;
  }
}


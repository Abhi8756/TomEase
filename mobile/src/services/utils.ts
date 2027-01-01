import { API_URL } from './api';

/** Turns a relative storage path like `/storage/gradcams/xyz.jpg` into a full URL. */
export function getImageUrl(url: string | null | undefined): string {
  if (!url) return '';
  if (url.startsWith('http')) return url;
  return `${API_URL}${url}`;
}

export function getDiseaseColor(disease: string): string {
  if (disease === 'Healthy') return '#10b981';
  if (disease === 'TYLCV') return '#ef4444';
  return '#f59e0b';
}

export function getSeverityLabel(confidence: number): string {
  if (confidence > 0.9) return 'High Confidence';
  if (confidence > 0.7) return 'Moderate Confidence';
  return 'Low Confidence';
}

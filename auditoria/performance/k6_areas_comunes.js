import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://host.docker.internal:8000';
const CONDOMINIO_ID = __ENV.CONDOMINIO_ID || '3fa85f64-5717-4562-b3fc-2c963f66afa6';
const AUTH_TOKEN = __ENV.AUTH_TOKEN || '';
const VUS = Number(__ENV.VUS || 10);
const DURATION = __ENV.DURATION || '30s';

if (!AUTH_TOKEN) {
  throw new Error('Falta la variable de entorno AUTH_TOKEN (JWT de rol AUDITOR).');
}

export const options = {
  vus: VUS,
  duration: DURATION,
  thresholds: {
    http_req_duration: ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
    checks: ['rate>0.99'],
  },
};

export function setup() {
  const url = `${BASE_URL}/api/v1/condominios/${CONDOMINIO_ID}/areas?limit=50&offset=0`;
  const res = http.get(url, {
    headers: {
      Authorization: `Bearer ${AUTH_TOKEN}`,
      Accept: 'application/json',
    },
  });

  if (res.status !== 200) {
    throw new Error(
      `Pre-chequeo falló con HTTP ${res.status}. Verifica el token JWT y que los seeds estén cargados.`
    );
  }
}

export default function () {
  const url = `${BASE_URL}/api/v1/condominios/${CONDOMINIO_ID}/areas?limit=50&offset=0`;
  const res = http.get(url, {
    headers: {
      Authorization: `Bearer ${AUTH_TOKEN}`,
      Accept: 'application/json',
    },
    tags: { endpoint: 'listar_areas_comunes' },
  });

  check(res, {
    'status es 200': (r) => r.status === 200,
    'respuesta es arreglo JSON': (r) => {
      try {
        return Array.isArray(r.json());
      } catch (_) {
        return false;
      }
    },
    'devuelve al menos 1 area': (r) => {
      try {
        return r.json().length > 0;
      } catch (_) {
        return false;
      }
    },
  });

  sleep(0.2);
}

import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, fetchCVBlobUrl } from './api';
afterEach(() => vi.unstubAllGlobals());
describe('API client', () => {
  it('keeps browser URLs on the gateway and passes the signed token', async () => {
    const fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        id: 'saved'
      })
    });
    vi.stubGlobal('fetch', fetch);
    expect(await api('/application/applications', {
      method: 'POST',
      token: 'signed',
      body: {
        cv_id: 'cv'
      }
    })).toEqual({
      id: 'saved'
    });
    expect(fetch).toHaveBeenCalledWith('/api/application/applications', expect.objectContaining({
      method: 'POST',
      headers: {
        Authorization: 'Bearer signed',
        'Content-Type': 'application/json'
      }
    }));
  });
  it('surfaces validation errors without reporting success', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      json: async () => ({
        detail: [{
          loc: ['body', 'email'],
          msg: 'Email không hợp lệ'
        }]
      })
    }));
    await expect(api('/account/auth/register')).rejects.toThrow('email: Email không hợp lệ');
  });
  it('expires the session when a protected request is unauthorized', async () => {
    const listener = vi.fn();
    window.addEventListener('session-expired', listener, {
      once: true
    });
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({
        detail: 'Hết hạn'
      })
    }));
    await expect(api('/account/me', {
      token: 'expired'
    })).rejects.toThrow('Hết hạn');
    expect(listener).toHaveBeenCalledOnce();
  });
  it('gives a controlled connection error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    await expect(api('/job/jobs')).rejects.toThrow('Không kết nối được máy chủ');
  });
  it('fetches CV PDF preview bytes as an authenticated application/pdf blob URL', async () => {
    const createUrl = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:cv-preview');
    const fetch = vi.fn().mockResolvedValue({
      ok: true,
      arrayBuffer: async () => new Uint8Array([37, 80, 68, 70]).buffer
    });
    vi.stubGlobal('fetch', fetch);
    const url = await fetchCVBlobUrl('/api/account/cvs/123/download?application_id=456', 'recruiter-jwt');
    expect(url).toBe('blob:cv-preview');
    expect(fetch).toHaveBeenCalledWith(
      '/api/account/cvs/123/download?application_id=456',
      expect.objectContaining({
        headers: { Authorization: 'Bearer recruiter-jwt' }
      })
    );
    const createdBlob = createUrl.mock.calls[0][0];
    expect(createdBlob).toBeInstanceOf(Blob);
    expect(createdBlob.type).toBe('application/pdf');
    createUrl.mockRestore();
  });
});

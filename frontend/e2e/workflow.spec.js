import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { readFile } from 'node:fs/promises';

function syntheticCV() {
  const text = 'BT /F1 12 Tf 45 755 Td (Sales associate. 5 years of retail sales experience.) Tj ET\n';
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    `<< /Length ${Buffer.byteLength(text)} >>\nstream\n${text}endstream`
  ];
  let pdf = '%PDF-1.4\n';
  const offsets = ['0000000000 65535 f '];
  objects.forEach((object, i) => {
    offsets.push(`${String(Buffer.byteLength(pdf)).padStart(10, '0')} 00000 n `);
    pdf += `${i + 1} 0 obj\n${object}\nendobj\n`;
  });
  const xref = Buffer.byteLength(pdf);
  pdf += `xref\n0 ${offsets.length}\n${offsets.join('\n')}\ntrailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return { name: 'cv.pdf', mimeType: 'application/pdf', buffer: Buffer.from(pdf) };
}

test('candidate keeps the uploaded PDF across sessions before applying to a job', async ({ page }) => {
  const email = `cv-demo-${randomUUID()}@example.com`;
  const password = randomUUID();
  const title = 'Retail sales sample CV';
  const file = syntheticCV();
  await page.goto('/register');
  await page.getByLabel('Họ và tên').fill('Morgan Reed');
  await page.getByLabel('Bạn là').selectOption('Candidate');
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Mật khẩu').fill(password);
  await page.getByRole('button', { name: 'Tạo tài khoản' }).click();
  await page.getByRole('link', { name: 'Hồ sơ & CV' }).click();
  await page.getByLabel('Tên phiên bản').fill(title);
  await page.getByLabel('File PDF').setInputFiles(file);
  await page.getByRole('button', { name: 'Tải CV lên' }).click();
  await expect(page.getByText(title, { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Đăng xuất' }).click();
  await page.getByRole('link', { name: 'Đăng nhập', exact: true }).click();
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Mật khẩu').fill(password);
  await page.getByRole('button', { name: 'Đăng nhập' }).click();
  await page.getByRole('link', { name: 'Hồ sơ & CV' }).click();
  await page.getByRole('button', { name: 'Xem đặc trưng' }).click();
  await expect(page.getByText('sales associate', { exact: true })).toBeVisible();
  await expect(page.getByText('retail sales', { exact: true })).toBeVisible();
  await expect(page.getByText('retail sales · 5 years', { exact: true })).toBeVisible();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: `Tải ${title}`, exact: true }).click();
  const saved = await download;
  expect(await readFile(await saved.path())).toEqual(file.buffer);
  await page.getByRole('button', { name: `Xóa ${title}`, exact: true }).click();
  await page.getByRole('button', { name: 'Hủy', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Việc làm gợi ý' })).toBeVisible();
  await page.getByRole('button', { name: `Xóa ${title}`, exact: true }).click();
  await page.getByRole('button', { name: 'Xóa khỏi thư viện' }).click();
  await expect(page.getByText('Thư viện chưa có CV.')).toBeVisible();
  await page.reload();
  await expect(page.getByText('Thư viện chưa có CV.')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Việc làm gợi ý' })).toHaveCount(0);
});

test('recruiter publishes, candidate applies, recruiter reviews, candidate sees result', async ({
  browser
}) => {
  const recruiterContext = await browser.newContext();
  const candidateContext = await browser.newContext();
  const recruiter = await recruiterContext.newPage();
  const candidate = await candidateContext.newPage();
  const suffix = Date.now();
  const register = async (page, role, name) => {
    await page.goto('/register');
    await page.getByLabel('Họ và tên').fill(name);
    await page.getByLabel('Bạn là').selectOption(role);
    await page.getByLabel('Email', {
      exact: true
    }).fill(`${role.toLowerCase()}${suffix}@example.com`);
    await page.getByLabel('Mật khẩu').fill('BrowserDemo123!');
    await page.getByRole('button', {
      name: 'Tạo tài khoản'
    }).click();
    await expect(page.getByRole('button', {
      name: 'Đăng xuất'
    })).toBeVisible();
  };
  await register(recruiter, 'Recruiter', 'Demo Recruiter');
  await recruiter.goto('/company');
  await recruiter.getByLabel('Tên công ty').fill(`E2E Company ${suffix}`);
  await recruiter.getByLabel('Giới thiệu công ty').fill('A fictional company for the browser workflow test.');
  await recruiter.getByRole('button', {
    name: 'Tạo công ty'
  }).click();
  await expect(recruiter.getByRole('status').filter({ hasText: 'Đã lưu hồ sơ công ty' })).toBeVisible();
  await recruiter.goto('/recruiter/jobs/new');
  await recruiter.getByLabel('Tên vị trí').fill(`Python E2E ${suffix}`);
  await recruiter.getByLabel('Địa điểm', {
    exact: true
  }).fill('Hanoi');
  await recruiter.getByLabel('Mức lương').fill('VND 20–30 million per month');
  const deadline = new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 16);
  await recruiter.getByLabel('Hạn ứng tuyển').fill(deadline);
  await recruiter.getByLabel('Mô tả công việc').fill('Build and maintain APIs using Python and FastAPI.');
  await recruiter.getByLabel('Yêu cầu ứng viên').fill('Experience with Python, React and PostgreSQL.');
  await recruiter.getByRole('button', {
    name: 'Lưu bản nháp'
  }).click();
  await expect(recruiter.getByRole('heading', {
    name: `Python E2E ${suffix}`
  })).toBeVisible();
  await recruiter.getByRole('button', {
    name: 'Đăng tin',
    exact: true
  }).click();
  await expect(recruiter.locator('.badge.Published')).toHaveText('Đang tuyển');
  await register(candidate, 'Candidate', 'Demo Candidate');
  await candidate.goto('/profile');
  await candidate.getByLabel('Kỹ năng').fill('Python, React');
  await candidate.getByRole('button', {
    name: 'Lưu hồ sơ'
  }).click();
  await expect(candidate.getByRole('status').filter({ hasText: 'Đã lưu hồ sơ cá nhân' })).toBeVisible();
  await candidate.getByLabel('Tên phiên bản').fill('CV browser demo');
  await candidate.getByLabel('File PDF').setInputFiles(syntheticCV());
  await candidate.getByRole('button', {
    name: 'Tải CV lên'
  }).click();
  await expect(candidate.getByText('CV browser demo', {
    exact: true
  })).toBeVisible();
  await candidate.goto('/');
  await candidate.getByRole('textbox', {
    name: 'Từ khóa công việc'
  }).fill(`Python E2E ${suffix}`);
  await candidate.getByRole('button', {
    name: 'Tìm việc',
    exact: true
  }).click();
  await candidate.getByRole('heading', {
    name: `Python E2E ${suffix}`
  }).click();
  await candidate.getByLabel('Lời giới thiệu').fill('I would like to join the product team.');
  await candidate.getByRole('button', {
    name: 'Gửi hồ sơ ứng tuyển'
  }).click();
  await candidate.getByRole('link', {
    name: 'Xem hồ sơ đã nộp'
  }).click();
  await expect(candidate.locator('.badge.Submitted')).toBeVisible();
  const applicationUrl = candidate.url();
  await recruiter.goto('/recruiter');
  await recruiter.getByRole('link', {
    name: '1 hồ sơ'
  }).click();
  await recruiter.getByRole('heading', {
    name: 'Demo Candidate'
  }).click();
  const download = recruiter.waitForEvent('download');
  await recruiter.getByRole('button', {
    name: 'Tải CV PDF'
  }).click();
  expect((await download).suggestedFilename()).toBe('JobApply-CV.pdf');
  await recruiter.getByRole('button', {
    name: 'Đang xét',
    exact: true
  }).click();
  await expect(recruiter.locator('.badge.Reviewing')).toBeVisible();
  await candidate.goto(applicationUrl);
  await expect(candidate.locator('.badge.Reviewing')).toBeVisible();
  await expect(candidate.getByText('Đã nộp → Đang xét')).toBeVisible();
  // Keep test records for diagnosis without leaving a test vacancy in public search.
  await recruiter.goto('/recruiter');
  await recruiter.getByRole('button', { name: 'Đóng tin', exact: true }).click();
  await expect(recruiter.locator('.badge.Closed')).toBeVisible();
  await recruiterContext.close();
  await candidateContext.close();
});
test('search page is responsive, filters work, empty results are explicit', async ({
  page
}) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/');
  await expect(page.getByRole('heading', {
    name: 'Việc làm dành cho bạn.'
  })).toBeVisible();
  await expect(page.locator('.results .loading')).toHaveCount(0);
  await page.screenshot({
    path: 'test-results/home-desktop.png',
    fullPage: true
  });
  await page.setViewportSize({
    width: 390,
    height: 844
  });
  await page.screenshot({
    path: 'test-results/home-mobile.png',
    fullPage: true
  });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('textbox', {
    name: 'Từ khóa công việc'
  }).fill('no-such-job-xyz123');
  await page.getByRole('button', {
    name: 'Tìm việc',
    exact: true
  }).click();
  await expect(page.getByRole('heading', {
    name: 'Chưa tìm thấy cơ hội phù hợp'
  })).toBeVisible();
  await page.getByRole('button', {
    name: 'Đặt lại',
    exact: true
  }).click();
  await expect(page).toHaveURL(/\/$/);
  // Router navigation commits asynchronously; wait for checked state after the click.
  await page.getByLabel('Từ xa', {
    exact: true
  }).click();
  await expect(page).toHaveURL(/work_mode=Remote/);
  await expect(page.getByLabel('Từ xa', { exact: true })).toBeChecked();
  expect(errors).toEqual([]);
});

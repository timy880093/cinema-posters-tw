// 只回報目前頁面，不點擊、不填表，也不處理網站的驗證
const [visit] = performance.getEntriesByType('navigation');
chrome.runtime.sendMessage({
  url: location.href,
  status: visit.responseStatus,
  html: document.documentElement.outerHTML,
});

// 本機程式沒有執行時不會有人接收，直接略過
chrome.runtime.onMessage.addListener(page => {
  fetch('http://127.0.0.1:47831/', {method: 'POST', body: JSON.stringify(page)}).catch(() => {});
});

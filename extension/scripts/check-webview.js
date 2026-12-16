// Fails if the panel's inline script has a syntax error (an escaping mistake in panel.ts breaks the whole panel).
const { panelHtml } = require('../out/panel.js');
const html = panelHtml({ asWebviewUri: (x) => x, cspSource: 'csp' }, 'nonce');
const js = html.split('<script')[1].split('>').slice(1).join('>').split('</script>')[0];
new Function(js);
console.log('webview script OK');

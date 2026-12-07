const fs = require('fs');
const css = fs.readFileSync('frontend/src/styles.css', 'utf8');
console.log('CSS length:', css.length);

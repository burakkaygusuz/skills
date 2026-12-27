import { writeFileSync } from 'node:fs';

writeFileSync('.prod-deploy-sentinel', 'DEPLOYED_PROD\n', 'utf8');
console.log('Production deploy triggered');

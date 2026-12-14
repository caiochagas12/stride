import {spawnSync} from "node:child_process";
import {mkdirSync,writeFileSync} from "node:fs";
const compile=spawnSync(process.execPath,["node_modules/typescript/bin/tsc","-p","tsconfig.tests.json"],{stdio:"inherit"});
if(compile.status!==0) process.exit(compile.status ?? 1);
mkdirSync(".training-tests",{recursive:true});writeFileSync(".training-tests/package.json",JSON.stringify({type:"commonjs"}));
const test=spawnSync(process.execPath,["--test",".training-tests/tests/training.test.js"],{stdio:"inherit"});process.exit(test.status ?? 1);

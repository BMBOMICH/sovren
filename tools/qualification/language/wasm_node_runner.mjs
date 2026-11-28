import fs from 'node:fs';
import {Runtime} from '../../../compilers/webassembly/shared/sovren-runtime.mjs';
const [image,...args]=process.argv.slice(2);
const runtime=await new Runtime({programName:image}).instantiate(fs.readFileSync(image));
const result=await runtime.run(args);
process.stdout.write(result.stdout);process.stderr.write(result.stderr);process.exitCode=result.rc;

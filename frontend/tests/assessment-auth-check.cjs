// Execute the actual sign-in state machine with deterministic Cognito SDK boundaries.
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');
const assert = require('node:assert/strict');
const source = fs.readFileSync(require('node:path').join(__dirname, '../src/auth/cognitoCustom.ts'), 'utf8').replaceAll('import.meta.env', 'testEnv');
function client(first = 'DONE', enabled = '1') {
  let storage, configured;
  const values = new Map();
  const result = step => step === 'DONE' ? {isSignedIn:true,nextStep:{signInStep:'DONE'}}
    : {isSignedIn:false,nextStep:{signInStep:step === 'TOTP' ? 'CONFIRM_SIGN_IN_WITH_TOTP_CODE' : 'CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED'}};
  const context = {exports:{}, testEnv:{VITE_COGNITO_USER_POOL_ID:'ap-southeast-1_Staff',VITE_COGNITO_CLIENT_ID:'staffclient',
      VITE_ASSESSMENT_ENABLED:enabled,VITE_ASSESSMENT_USER_POOL_ID:'ap-southeast-1_Assessment',VITE_ASSESSMENT_CLIENT_ID:'assessmentclient'},
    sessionStorage:{removeItem:key=>values.delete(key)},
    require:name=> name === 'aws-amplify' ? {Amplify:{configure:value=>{configured=value.Auth.Cognito;}}}
      : name === 'aws-amplify/auth/cognito' ? {cognitoUserPoolsTokenProvider:{setKeyValueStorage:value=>{storage=value;}}}
      : {signIn:async()=>{await storage.setItem('sdk.refreshToken','fixture-refresh');return result(first);},
         confirmSignIn:async()=>result('DONE'),fetchAuthSession:async()=>({tokens:{accessToken:{payload:{exp:Math.floor(Date.now()/1000)+900},toString:()=> 'fixture-access'}}})},
  };
  vm.runInNewContext(ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText,context);
  return {api:context.exports,config:()=>configured};
}
async function run() {
  for (const email of ['admin@crm.com',' AGENT1@CRM.COM ']) {
    const c=client(); const value=await c.api.startCustomSignIn(email,'fixture-only-password');
    assert.equal(value.kind,'DONE');assert.equal(value.provider,'assessment');assert.equal(c.config().userPoolClientId,'assessmentclient');
  }
  const staff=client();
  await assert.rejects(staff.api.startCustomSignIn('ordinary@example.test','fixture-only-password'),/authenticator verification/);
  assert.equal(staff.config().userPoolClientId,'staffclient');
  const staged=client('DONE','0');
  await assert.rejects(staged.api.startCustomSignIn('admin@crm.com','fixture-only-password'),/authenticator verification/);
  const mfa=client('TOTP');
  assert.equal((await mfa.api.startCustomSignIn('ordinary@example.test','fixture-only-password')).kind,'TOTP');
  assert.equal((await mfa.api.answerCustomChallenge('123456')).provider,'staff');
  const password=client('NEW_PASSWORD');
  assert.equal((await password.api.startCustomSignIn('agent1@crm.com','fixture-only-password')).kind,'NEW_PASSWORD');
  assert.equal((await password.api.answerCustomChallenge('another-fixture-password')).provider,'assessment');
  await assert.rejects(password.api.startCustomSignIn('ordinary@example.test','fixture-only-password').then(async v=>{
    if(v.kind==='NEW_PASSWORD') return password.api.answerCustomChallenge('another-fixture-password');
  }),/authenticator verification/);
  const recovery=client();
  await assert.rejects(recovery.api.requestCustomPasswordReset('admin@crm.com'),/project operator/);
  console.log('Assessment auth: exact-account routing, unchanged staff MFA, staged denial, first-password completion, provider switching and operator recovery pass.');
}
run().catch(error=>{console.error(error);process.exitCode=1;});

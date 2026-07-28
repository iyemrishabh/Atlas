# Our Problem-Solving Journey: Building Atlas

Building an enterprise-grade, multi-account infrastructure orchestration platform like Atlas comes with its fair share of complex engineering challenges. Throughout the development lifecycle, we encountered several roadblocks. Instead of working around them, we treated each challenge as an opportunity to implement industry best practices. 

Here is a look at the major technical challenges we faced and exactly how we solved them.

---

### 1. The Challenge: DynamoDB Serialization Failures
**What happened:** When trying to save complex domain models (like our `Lob`, `Account`, and `Component` objects) into Amazon DynamoDB, the application crashed. DynamoDB requires strictly typed dictionaries, and it didn't know how to natively handle our nested Python objects and ENUMs.
**How we solved it:** We completely refactored our core domain models to inherit from **Pydantic v2**. By utilizing Pydantic's `model_dump()` and `model_validate()` methods inside our Repository layer, we created a seamless translation layer. This ensured that our application could work with rich, typed Python objects, while DynamoDB received the perfectly formatted JSON dictionaries it required.

### 2. The Challenge: Flaky AWS Mocks in Unit Tests
**What happened:** As we rapidly expanded our `pytest` unit testing suite, tests started failing randomly. We were using the `moto` library to mock AWS services, but because different test files were spinning up their own isolated mocks, dependencies were missing. For example, a repository test would fail because the mock DynamoDB table didn't exist in that specific test's temporary universe.
**How we solved it:** We re-architected our testing strategy by centralizing all of our AWS mocks into a shared `conftest.py` file. We created global fixtures that automatically spun up a clean, perfectly initialized mock AWS environment (complete with DynamoDB tables and EventBridge buses) before each test ran. This stabilized the test suite and boosted our test coverage by over 20% in a single day.

### 3. The Challenge: CI/CD Security & Hardcoded Credentials
**What happened:** When building our GitHub Actions deployment pipelines, we needed a way for GitHub to authenticate with AWS. The legacy approach is to generate an IAM Access Key and Secret Key, and store them in GitHub. However, long-lived access keys are a massive security risk—if they leak, the entire AWS account is compromised.
**How we solved it:** We implemented an **OpenID Connect (OIDC)** trust relationship between AWS and GitHub. We wrote a CloudFormation template (`github_oidc_setup.yaml`) that established an Identity Provider in AWS. Now, instead of using passwords, GitHub securely requests a temporary, short-lived session token from AWS right before deployment. No permanent keys exist anywhere in our pipeline!

### 4. The Challenge: Complex Multi-Environment & Multi-Region Deployments
**What happened:** Our initial CI/CD pipeline was too rigid. It automatically deployed code on every push based on the branch name. However, our organization required strict manual control over deploying to highly isolated AWS accounts for Engineering (`eng`), Testing (`test`), and Production (`prod`), with the future goal of supporting multi-region deployments.
**How we solved it:** We completely tore down the automated push-pipeline and rebuilt it using GitHub's `workflow_dispatch`. We integrated **GitHub Environments**, which securely isolated the OIDC role ARNs for each specific AWS account. Then, we parameterized the pipeline with dropdowns for the Environment and AWS Region. We fed these dynamic parameters directly into our Serverless Application Model (SAM) commands (`sam deploy --config-env <env> --region <region>`). This gave us absolute, push-button control over complex multi-account infrastructure deployments.

### 5. The Challenge: Broken CI Builds from Leftover Code
**What happened:** During a rapid refactoring phase, we cleaned up some code in our test handlers but accidentally left behind a few unused mock variables (`mock_lob`, `mock_cat`). A developer pushed the code, expecting it to be fine since the tests passed locally.
**How we solved it:** We purposely built a strict "Quality Gate" into our CI/CD pipeline. The pipeline runs `ruff` (a blazing-fast Python linter) and `pytest` in parallel. The pipeline immediately detected the unused variables and blocked the build, protecting our AWS environments from deploying sloppy code. We removed the unused variables, ran `ruff --fix` to enforce PEP-8 standards, and the pipeline went green. This proved that our automated safety nets were working perfectly.

---

### Summary
Building Atlas wasn't just about writing code; it was about building a resilient, secure, and highly scalable system. By enforcing strict linting, writing robust unit tests, utilizing OIDC for passwordless authentication, and designing parameterized CI/CD pipelines, we ensured that this platform is truly enterprise-ready.

# DevDash - Developer Workspace

DevDash is an all-in-one coding environment for developers, featuring:

-   AI Assistant powered by Claude
-   Stack Overflow Search
-   Coding Challenges that can be run and executed against test cases

**Live site:** [www.devdash.online](https://www.devdash.online)

[![CI](https://github.com/mkiffer/DevDash/actions/workflows/ci.yml/badge.svg)](https://github.com/mkiffer/DevDash/actions/workflows/ci.yml)

## How a request flows

```mermaid
flowchart LR
    B[Browser] --> CF[CloudFront]
    CF -- "/*" --> S3[S3: React app]
    CF -- "/api/v1/coding/problems*" --> C[(CDN cache, 1 day)]
    C -- miss --> AG
    CF -- "/api/v1/*" --> AG[API Gateway]
    AG --> L[Lambda: FastAPI, Sydney]
    L --> N[(Neon Postgres, Sydney)]
    L --> X[Claude · Judge0 · Stack Exchange]
```

One CloudFront distribution serves both the frontend and the API, so the browser only ever talks to one origin. CloudFront adds a shared-secret header to API requests, and the backend rejects anything without it.

## Design & Architecture

This project is built with a modern, decoupled architecture, separating the frontend and backend concerns. This allowed for independent development, deployment, and scaling of each part of the application.

### Frontend

The frontend is a modern single-page application (SPA) built with a focus on developer experience, performance, and maintainability.

-   **Framework & Language:** Built with **React** and **TypeScript**. This choice provides a component-based architecture with static typing, which is enables building maintainable and scalable user interfaces. **Vite** is used as the build tool for its fast development server and optimized build process.
-   **Styling:** Styled using **Tailwind CSS** and **shadcn/ui**. This approach allowed for rapid development and easy maintenance of a consistent design system without writing custom CSS. `shadcn/ui` provides a set of accessible and composable components that are copied into the project, allowing for full ownership and customization.
-   **Deployment Architecture (S3 + CloudFront):** The frontend is deployed as a static site. The GitHub Actions pipeline builds the application and syncs the static assets to an **AWS S3 bucket**. An **AWS CloudFront** distribution sits in front of the bucket, providing a global Content Delivery Network (CDN).
    -   **Trade-off:** While this serverless architecture is highly scalable, performant, and cost-effective, it introduced some complexity during setup compared to a traditional monolithic server, including a separate CI/CD pipeline. The same CloudFront distribution also routes `/api/v1/*` to the backend, so the browser calls the API on its own origin and CORS is not involved in production.

### Backend

The backend is an asynchronous API designed for scalability and ease of maintenance.

-   **Framework & Language:** Built with **Python** and **FastAPI**. FastAPI was chosen for its performance (on par with NodeJS and Go) and its automatic generation of interactive API documentation (Swagger UI), which has been valuable during development and testing. **Pydantic** is used for data validation, ensuring data integrity at the API boundary.
-   **Database:** A **PostgreSQL** database is used for data persistence, managed with the **SQLAlchemy** ORM for robust and type-safe database interactions.
-   **Deployment Architecture (Lambda + API Gateway + Neon):** The backend is a **Docker** container image, pushed to **Amazon ECR** and run on **AWS Lambda** (Sydney) behind an **API Gateway HTTP API**. CloudFront forwards `/api/v1/*` to API Gateway and adds a shared-secret header that the backend checks, so the API only answers requests that came through CloudFront. The database is **Neon** serverless Postgres, also in Sydney.
    -   **History:** The backend originally ran on App Runner with RDS. It was moved in June 2026 because those services bill per hour whether or not anyone visits. The current stack costs a few cents a month at this project's traffic.
    -   **Trade-off:** Lambda and Neon both scale to zero, which is what makes them cheap, but it means cold starts: after a quiet period the first request waits for a new Lambda container and for Neon to wake its database. SQLAlchemy's `NullPool` is used, so each request opens a fresh connection through Neon's pooler. Connections held by a container that Lambda has frozen between requests can go stale, and every container would keep its own pool, so pooling is left to Neon. The cost is a connection setup on every request, which is why the database's location matters so much (see Performance below).
-   **Performance (November 2026):** Challenges took about 2.3 s to load warm and 8 s after a quiet period. The main cause was the database sitting in the US while Lambda ran in Sydney, so each of a request's database round trips crossed the Pacific. Moving Neon to Sydney brought a warm request down to about 0.16 s. Challenge reads are now also cached at CloudFront for a day, so most visitors get them in under 0.1 s without waking Lambda or the database. The reasoning for each change, and the alternatives considered, are in `OPEN_QUESTIONS_AND_CONCERNS.md`.

## Project Structure

-   `devdash/backend`: FastAPI Python backend
-   `devdash/frontend`: React TypeScript frontend
-   `.github/workflows`: CI (tests on pull requests) and deployment pipelines; a push to `main` deploys
-   `OPEN_QUESTIONS_AND_CONCERNS.md`: design decisions, fixes and their reasoning, and open questions

## Running locally

You'll need Python 3.11, Node 20 and a Postgres database (a local one, or a free Neon branch).

**Backend.** Create `devdash/.env` with at least `DATABASE_URL` and `SECRET_KEY`. Add `ANTHROPIC_API_KEY`, `JUDGE0_API_KEY` and `STACK_EXCHANGE_API_KEY` to use the chat, code submission and search. Leave `ORIGIN_SHARED_SECRET` unset so the CloudFront check is skipped.

```bash
cd devdash/backend
pip install -r requirements.txt
alembic upgrade head               # create the tables
python scripts/seed_problems.py    # load the coding challenges
uvicorn app.main:app --reload --port 8080
```

Interactive API docs are then at http://localhost:8080/docs.

**Frontend.** The API address defaults to `http://localhost:8080/api/v1`. Set `VITE_API_BASE_URL` to point it elsewhere.

```bash
cd devdash/frontend
npm install
npm run dev                        # http://localhost:5173
```

**Tests.** `pytest` in `devdash/backend` (it uses in-memory SQLite, so it needs no database) and `npm run test -- --run` in `devdash/frontend`. Both run in CI on every pull request.

## What I'd do next

The full list, with reasoning, is in [`OPEN_QUESTIONS_AND_CONCERNS.md`](OPEN_QUESTIONS_AND_CONCERNS.md). The most important items are:

-   **Per-user cost limits.** Code submission is public and spends the Judge0 quota on every call, and chat has no per-user token budget. API Gateway throttling caps total traffic, but not one user's share of it.
-   **Generic error responses.** Some handlers still return internal exception text to the client. That text should be logged on the server instead.
-   **Sign-up validation.** Email format and password length aren't checked yet.
-   **Token refresh.** Logins expire after 30 minutes with no refresh.
-   **Cold starts.** The first request after a quiet period still takes about 6 seconds. Provisioned concurrency would fix it, but costs more each month than this project's traffic justifies.

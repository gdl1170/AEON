# Contributing

## Code Style

### Backend (Python)

- **Formatter**: Ruff (`ruff format`)
- **Linter**: Ruff (`ruff check`)
- **Type checker**: mypy (strict)
- **Line length**: 120

```bash
cd backend
ruff check . --fix
ruff format .
mypy .
```

### Frontend (TypeScript/React)

- Uses default Next.js TypeScript config
- TailwindCSS for styling (utility classes over custom CSS)
- Components in `components/`, pages in `pages/`

```bash
cd frontend
npm run lint    # tsc --noEmit
```

## Testing

### Backend

```bash
cd backend
source venv/bin/activate
pytest                          # all tests
pytest tests/ -v                # verbose
pytest tests/test_api.py        # single file
pytest --cov=. --cov-report=term  # coverage report
```

Coverage threshold: 60% (enforced in CI).

### Frontend

```bash
cd frontend
npm test          # jest
```

## Pull Request Checklist

- [ ] Code compiles/type-checks without errors
- [ ] Ruff passes (backend)
- [ ] All tests pass
- [ ] Coverage >= 60%
- [ ] New features include tests
- [ ] API changes documented in `API.md`
- [ ] i18n strings added to `locales/{it,en}.ts`
- [ ] Observatory events registered if module produces cognitive state changes
- [ ] No secrets committed
- [ ] `state.json` not included in PR

## Project Structure

```
AEON/
├── backend/
│   ├── api/           # FastAPI routes
│   ├── core/          # All cognitive modules (~90 files)
│   ├── models/        # Data classes
│   ├── tests/         # pytest tests
│   ├── main.py        # Entry point
│   └── requirements.txt
├── frontend/
│   ├── components/    # React components
│   ├── pages/         # Next.js pages
│   ├── locales/       # i18n translations
│   ├── contexts/      # React contexts
│   └── styles/        # CSS
├── docker-compose.yml
└── *.md              # Documentation
```

## Adding a New Module

1. Create file in `backend/core/your_module.py`
2. Add class with `get_state()` method returning a dict
3. Wire into `AEONState` in `state_manager.py` (add to `__init__`, `_bind_modules`, `get_state`)
4. Register in `persistence.py` (`_module_to_dict` / `_module_from_dict`)
5. Add routes in `api/routes.py`
6. For observability: register events in `EvolutionEventCollector` and add observatory integration in `observatory.py`
7. Add i18n strings in `locales/{it,en}.ts`
8. Write tests in `backend/tests/`

## i18n

All user-facing strings go through `useLanguage()`:

```tsx
const { t } = useLanguage();
return <h1>{t.yourSection.key}</h1>;
```

Add keys to both `locales/it.ts` (default) and `locales/en.ts`.

## Commit Messages

Follow conventional commits:
- `feat:` new feature
- `fix:` bug fix
- `docs:` documentation
- `refactor:` code restructuring
- `test:` test changes
- `chore:` maintenance

## CI/CD

GitHub Actions runs on push/PR:
1. Ruff lint + format check
2. mypy type check
3. pytest with coverage (>= 60%)
4. Frontend build check

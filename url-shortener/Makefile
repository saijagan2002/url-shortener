up:
	docker-compose up --build

down:
	docker-compose down

migrate:
	docker-compose exec api alembic upgrade head

test:
	docker-compose exec api pytest tests/ -v

logs:
	docker-compose logs -f

shell:
	docker-compose exec api bash

.PHONY: test check site serve weekly models
test:
	python3 -m unittest discover -s tests -q
check: test
	npm run --silent check
	python3 -m autoetymon check
site:
	python3 -m autoetymon site
	npm run --silent build
serve: site
	python3 -m http.server 8123 --bind 127.0.0.1 --directory dist
weekly:
	python3 -m autoetymon weekly
models:
	python3 -m autoetymon models

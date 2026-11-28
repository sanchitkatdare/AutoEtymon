.PHONY: test check site serve weekly calibrate
test:
	python3 -m unittest discover -s tests -q
check: test
	python3 -m autoetymon check
site:
	python3 -m autoetymon site
serve: site
	python3 -m http.server 8123 --bind 127.0.0.1 --directory site
weekly:
	python3 -m autoetymon weekly
calibrate:
	python3 -m autoetymon calibrate

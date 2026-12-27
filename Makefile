.PHONY: run test demo bad clean

run:
	python3 run.py --data data --out out

test:
	python3 -m unittest tests.test_pipeline -v

demo:
	python3 demo/demo.py

bad:
	python3 tests/make_bad_inputs.py

clean:
	rm -rf out tests/bad_inputs_data tests/bad_inputs_out tests/tiny_out

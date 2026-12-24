"""The command a2a-common-form: common_form.py's own main with the same arguments, nothing added."""
import sys

import common_form


def main():
    sys.exit(common_form.main(sys.argv[1:]))

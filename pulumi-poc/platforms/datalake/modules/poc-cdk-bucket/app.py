from pathlib import Path

from engine.cdk.stack import StackProgram

StackProgram.from_module(Path(__file__).parent).run()

from typing import Any, Callable, List, Tuple
import z3

class Config:
    debug = False

    @staticmethod
    def debug_print(s):
        print(s)

######################################################################
# the first example
# the sketch:
'''
H ::= V O V
V ::= x | 0 | 1
O ::= + | -
'''

class H:
    def __init__(self, solver, depth=3) -> None:
        self.solver = solver
        self.v1 = V(solver)
        self.o = O(solver)
        self.v2 = V(solver)

    def gen_cons(self, vars):
        return self.o.gen_cons(vars)(self.v1.gen_cons(vars), self.v2.gen_cons(vars))

    def to_string(self, vars):
        s1 = self.v1.to_string(vars)
        s_o = self.o.to_string(vars)
        s2 = self.v2.to_string(vars)
        return f"{s1} {s_o} {s2}"


class V:
    def __init__(self, solver) -> None:
        self.solver = solver
        self.selector = z3.FreshInt("x_")
        solver.add(z3.And(self.selector>=0, self.selector<=2))

    def gen_cons(self, vars):
        return z3.If(self.selector==0, 
                  vars["x"],
                  z3.If(self.selector==1,
                     0,
                     1))

    def to_string(self, vars):
        v = self.solver.model().eval(self.selector).as_long()
        match v:
            case 0: return vars["x"]
            case 1: return "0"
            case 2: return "1"
            case _: raise ValueError()


class O:
    def __init__(self, solver) -> None:
        self.solver = solver
        self.selector = z3.FreshInt("x_")
        solver.add(z3.And(self.selector>=0, self.selector<=1))

    def gen_cons(self, vars):
        return lambda x, y: z3.If(self.selector==0,
                     x + y,
                     x - y)
    
    def to_string(self, vars):
        v = self.solver.model().eval(self.selector).as_long()
        match v:
            case 0: return "+"
            case 1: return "-"
            case _: raise ValueError()
    
# IO spec
solver = z3.Solver()
tree = H(solver)
io_spec = z3.And([tree.gen_cons({"x": 0}) == 1,
                    tree.gen_cons({"x": 1}) == 1,
                    tree.gen_cons({"x": 2}) == 0
                    ])
solver.add(io_spec)
res = solver.check()
if res == z3.sat:
    print("sat")
    print(tree.to_string({"x": "x"}))
else:
    print("unsat")

# functional spec
solver = z3.Solver()
tree = H(solver)
logic_spec = z3.And([z3.ForAll(z3.Int("x"), 
                               tree.gen_cons({"x": z3.Int("x")}) == z3.Int("x")+1)])
solver.add(logic_spec)
res = solver.check()
if res == z3.sat:
    print("sat")
    print(tree.to_string({"x": "x"}))
else:
    print("unsat")

######################################################################
# the second example
# the sketch:
'''
E ::= n | x | E + E | E - E | E * E
'''

class E:
    def __init__(self, solver, depth=3) -> None:
        self.solver = solver
        self.depth = depth
        self.selector = z3.FreshInt("x_")

        if depth < 0:
            raise ValueError()

        self.n = z3.FreshInt("n_")
        # to control the search space
        solver.add(z3.And(self.n>=0, self.n<=100))

        if depth == 0:
            solver.add(z3.And(self.selector>=0, 
                                      self.selector<=1))
            return
        
        solver.add(z3.And(self.selector>=0, 
                        self.selector<=4))
        self.left = E(solver, depth - 1)
        self.right = E(solver, depth - 1)

    def gen_cons(self, vars):
        if self.depth == 0:
            return z3.If(self.selector == 0, 
                         self.n,
                         vars["x"])
        return z3.If(self.selector == 0,
                     self.n,
                     z3.If(self.selector == 1,
                           vars["x"],
                           z3.If(self.selector == 2,
                                 self.left.gen_cons(vars) + self.right.gen_cons(vars),
                                 z3.If(self.selector == 3,
                                       self.left.gen_cons(vars) - self.right.gen_cons(vars),
                                       self.left.gen_cons(vars) * self.right.gen_cons(vars)))))

    def to_string(self, vars):
        v = self.solver.model().eval(self.selector).as_long()
        match v:
            case 0: 
                n = self.solver.model().eval(self.n).as_long()
                return str(n)
            case 1: return vars["x"]
            case 2:
                left_str = self.left.to_string(vars)
                right_str = self.right.to_string(vars)
                return f"{left_str} + {right_str}"
            case 3:
                left_str = self.left.to_string(vars)
                right_str = self.right.to_string(vars)
                return f"{left_str} - {right_str}"
            case 4:
                left_str = self.left.to_string(vars)
                right_str = self.right.to_string(vars)
                return f"({left_str}) * ({right_str})"
            case _: raise ValueError()


class Synthesize:
    
    def from_examples(self, 
                      max_depth: int,
                                grammar: Any,
                                arg_names: List[str],
                                io_specs: List[Tuple[List[int], int]]):
        for depth in range(max_depth+1):
            # IO spec
            solver = z3.Solver()
            tree = grammar(solver, depth)
            io_spec = []
            for each_io in io_specs:
                inputs, output = each_io
                the_dict = {}
                for i in range(len(arg_names)):
                    the_dict[arg_names[i]] = inputs[i]
                io_spec.append(tree.gen_cons(the_dict) == output)
            # print(io_spec)               
            solver.add(z3.And(io_spec))
            res = solver.check()
            if res == z3.sat:
                print("sat")
                code = tree.to_string({"x": "x"})
                # testing by predicting
                print(f"code:\ndef f(x):\n\treturn {code}")
                sample_input = 99
                sample_call = (f"(lambda x: {code})({sample_input})")
                the_result = eval(sample_call)
                print(f"f({sample_input}) = {the_result}")
                return
            else:
                # print("unsat")
                pass
        raise ValueError(f"max step reached: {max_depth}")

    # functional spec
    def from_spec(self,
                  max_depth,
                  grammar,
                  args: List[str],
                  vars,
                  cons):
        for depth in range(max_depth+1):
            solver = z3.Solver()
            tree = grammar(solver, depth)
            the_dict = {}
            for i in range(len(args)):
                the_dict[args[i]] = vars[i]
            spec = z3.And([z3.ForAll(vars, 
                                        tree.gen_cons(the_dict) == cons)])
            solver.add(spec)
            res = solver.check()
            if res == z3.sat:
                print("sat")
                code = tree.to_string({"x": "x"})
                # testing by predicting
                print(f"code:\ndef f(x):\n\treturn {code}")
                sample_input = 99
                sample_call = (f"(lambda x: {code})({sample_input})")
                the_result = eval(sample_call)
                print(f"f({sample_input}) = {the_result}")
                return
            else:
                pass
        
        raise ValueError(f"reach {max_depth}")



if __name__ == "__main__":

    Synthesize().from_examples(3,
                         E,
                         ["x"],
                         [([0], 1),
                          ([1], 2),
                          ([2], 3)])

    Synthesize().from_examples(3,
                         E,
                         ["x"],
                         [([0], 1),
                          ([1], 4),
                          ([2], 9),
                          ([3], 16)])

    Synthesize().from_spec(3,
                         E,
                         ["x"],
                         [z3.Int("x")],
                         z3.Int("x")+1)






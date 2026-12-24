"""Dense systems used by the panel solver."""

from .model import Matrix, Vector


class SingularMatrixError(ArithmeticError):
    """The linear system has no numerically stable unique solution."""


def solve_3x3(matrix: Matrix, rhs: Vector) -> Vector:
    """Solve a dense 3×3 system by Gaussian elimination and row pivoting."""
    rows = [[*row, value] for row, value in zip(matrix, rhs, strict=True)]
    scale = max(abs(value) for row in matrix for value in row)

    for column in range(3):
        pivot = max(range(column, 3), key=lambda row: abs(rows[row][column]))
        rows[column], rows[pivot] = rows[pivot], rows[column]
        diagonal = rows[column][column]
        if abs(diagonal) <= 1e-12 * scale:
            raise SingularMatrixError(f"Near-zero pivot in column {column + 1}.")

        for row in range(column + 1, 3):
            factor = rows[row][column] / diagonal
            rows[row][column] = 0.0
            for entry in range(column + 1, 4):
                rows[row][entry] -= factor * rows[column][entry]

    solution = [0.0, 0.0, 0.0]
    for row in (2, 1, 0):
        right = rows[row][3] - sum(
            rows[row][column] * solution[column] for column in range(row + 1, 3)
        )
        solution[row] = right / rows[row][row]
    return solution[0], solution[1], solution[2]



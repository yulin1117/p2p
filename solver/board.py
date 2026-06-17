from typing import List, Tuple, Set, Optional
import copy

class SudokuBoard:
    """
    表示 25x25 數獨盤面的資料結構。
    包含盤面驗證、MRV 啟發式空格搜尋，以及便於 P2P 傳輸的序列化方法。
    """
    def __init__(self, matrix: Optional[List[List[int]]] = None):
        # 25x25 數獨，0 代表空格，1-25 代表填入的數字
        if matrix:
            self.matrix = matrix
        else:
            self.matrix = [[0 for _ in range(25)] for _ in range(25)]

    def is_valid_move(self, row: int, col: int, val: int) -> bool:
        """
        檢查在指定位置 (row, col) 填入數字 val 是否符合 25x25 數獨規則。
        """
        if val < 1 or val > 25:
            return False

        # 1. 檢查整行 (Row) 是否重複
        if val in self.matrix[row]:
            return False

        # 2. 檢查整列 (Column) 是否重複
        for r in range(25):
            if self.matrix[r][col] == val:
                return False

        # 3. 檢查 5x5 的子宮格 (Subgrid) 是否重複
        # 25x25 數獨是由 25 個 5x5 的子宮格組成
        start_r = (row // 5) * 5
        start_c = (col // 5) * 5
        for r in range(start_r, start_r + 5):
            for c in range(start_c, start_c + 5):
                if self.matrix[r][c] == val:
                    return False

        return True

    def get_choices(self, row: int, col: int) -> Set[int]:
        """
        獲取特定空格 (row, col) 所有合法的候選數字集合。
        """
        if self.matrix[row][col] != 0:
            return set()

        # 初始化所有可能的候選數
        allowed = set(range(1, 26))

        # 排除同行已有的數字
        allowed -= set(self.matrix[row])

        # 排除同列已有的數字
        allowed -= {self.matrix[r][col] for r in range(25)}

        # 排除同個 5x5 子宮格已有的數字
        start_r = (row // 5) * 5
        start_c = (col // 5) * 5
        subgrid_vals = {
            self.matrix[r][c] 
            for r in range(start_r, start_r + 5) 
            for c in range(start_c, start_c + 5)
        }
        allowed -= subgrid_vals

        return allowed

    def get_empty_cells_sorted(self) -> List[Tuple[int, int]]:
        """
        獲取盤面上所有的空格，並採用 MRV (Minimum Remaining Values, 最少剩餘候選數) 啟發式算法進行排序。
        這能讓求解器優先嘗試「限制最多、最容易猜對」的格子，大幅提升 25x25 數獨的剪枝效率！
        """
        empty_cells = []
        for r in range(25):
            for c in range(25):
                if self.matrix[r][c] == 0:
                    choices = self.get_choices(r, c)
                    empty_cells.append(((r, c), len(choices)))

        # 依照候選數數量由小到大排序 (ASC)
        empty_cells.sort(key=lambda item: item[1])
        return [cell[0] for cell in empty_cells]

    def is_solved(self) -> bool:
        """
        檢查盤面是否已完全合法解出（無空格且無衝突）。
        """
        for r in range(25):
            for c in range(25):
                val = self.matrix[r][c]
                if val == 0:
                    return False
                # 暫時清空該格，用來檢驗該值在當前盤面是否合法
                self.matrix[r][c] = 0
                valid = self.is_valid_move(r, c, val)
                self.matrix[r][c] = val
                if not valid:
                    return False
        return True

    def clone(self) -> 'SudokuBoard':
        """
        深拷貝當前數獨盤面，便於在分叉搜尋 (Branching) 時不污染原始狀態。
        """
        return SudokuBoard(copy.deepcopy(self.matrix))

    def to_string(self) -> str:
        """
        將 25x25 盤面扁平化序列化為一個逗號分隔的字串。
        非常適合用來作為 P2P 網路傳輸、工作竊取 (Work Stealing) 的任務封包載體。
        """
        flat_list = [str(cell) for row in self.matrix for cell in row]
        return ",".join(flat_list)

    @classmethod
    def from_string(cls, data_str: str) -> 'SudokuBoard':
        """
        自序列化字串還原 25x25 數獨盤面。
        """
        parts = [int(x) for x in data_str.strip().split(",")]
        if len(parts) != 625:  # 25 * 25 = 625 cells
            raise ValueError(f"無效的盤面資料長度，預期 625 數字，實際取得 {len(parts)} 個")
        
        matrix = [parts[i:i+25] for i in range(0, 625, 25)]
        return cls(matrix)

    def print_board(self) -> None:
        """
        在終端機完美格式化輸出 25x25 盤面，便於本地偵錯。
        每 5x5 子宮格繪製一次邊界線。
        """
        for r in range(25):
            if r % 5 == 0 and r != 0:
                print("-" * 84)
            row_str = []
            for c in range(25):
                if c % 5 == 0 and c != 0:
                    row_str.append("|")
                val = self.matrix[r][c]
                val_str = f"{val:2d}" if val != 0 else " ."
                row_str.append(val_str)
            print(" ".join(row_str))
// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

contract Setup {
    bool public solved;

    function solve() external {
        solved = true;
    }

    function isSolved() external view returns (bool) {
        return solved;
    }
}

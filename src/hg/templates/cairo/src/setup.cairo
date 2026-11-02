#[starknet::interface]
pub trait ISetup<TContractState> {
    fn solve(ref self: TContractState);
    fn is_solved(self: @TContractState) -> bool;
}

#[starknet::contract]
pub mod setup {
    use starknet::storage::{StoragePointerReadAccess, StoragePointerWriteAccess};

    #[storage]
    struct Storage {
        solved: bool,
    }

    #[abi(embed_v0)]
    impl Setup of super::ISetup<ContractState> {
        fn solve(ref self: ContractState) {
            self.solved.write(true);
        }

        fn is_solved(self: @ContractState) -> bool {
            self.solved.read()
        }
    }
}

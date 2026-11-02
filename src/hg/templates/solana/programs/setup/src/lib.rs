use anchor_lang::prelude::*;

declare_id!("GyAa71fuAh3s1VGB2XPRKJh6rkC1syA2YzS7omTTtivT");

#[program]
pub mod setup {
    use super::*;

    pub fn initialize(ctx: Context<Initialize>) -> Result<()> {
        ctx.accounts.solved.solved = false;
        Ok(())
    }

    pub fn solve(ctx: Context<Solve>) -> Result<()> {
        ctx.accounts.solved.solved = true;
        Ok(())
    }

    pub fn is_solved(ctx: Context<IsSolved>) -> Result<bool> {
        Ok(ctx.accounts.solved.solved)
    }
}

#[account]
pub struct Solved {
    pub solved: bool,
}

#[derive(Accounts)]
pub struct Initialize<'info> {
    #[account(
        init,
        payer = payer,
        space = 8 + 1,
        seeds = [b"solved"],
        bump
    )]
    pub solved: Account<'info, Solved>,
    #[account(mut)]
    pub payer: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct Solve<'info> {
    #[account(mut, seeds = [b"solved"], bump)]
    pub solved: Account<'info, Solved>,
}

#[derive(Accounts)]
pub struct IsSolved<'info> {
    #[account(seeds = [b"solved"], bump)]
    pub solved: Account<'info, Solved>,
}
